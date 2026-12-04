import unittest
from rec_config_revision_chain import validate_chain
from rec_transaction_journal import digest


def entry(source, target, generation):
    revision = dict(schema_version=1, environment='REC', purpose='backup_key_rotation',
                    release_id='a'*40, image_id='sha256:'+'b'*64,
                    source_config_sha256=source, target_config_sha256=target,
                    key_generation=generation, production_authorized=False)
    return dict(revision_id=digest(revision), revision=revision)


class RevisionChainTests(unittest.TestCase):
    def test_valid_chain_is_not_authorization(self):
        result = validate_chain('a'*64, 0, [entry('a'*64,'b'*64,1), entry('b'*64,'c'*64,2)])
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(result['head_config_sha256'], 'c'*64)
        self.assertEqual(result['key_generation'], 2)
        self.assertFalse(result['operational_permit'])
        self.assertFalse(result['activation_executed'])

    def test_replay_gap_and_drift_refused(self):
        for entries in ([entry('a'*64,'b'*64,2)],
                        [entry('c'*64,'b'*64,1)],
                        [entry('a'*64,'b'*64,1),entry('b'*64,'a'*64,2)],
                        [entry('a'*64,'a'*64,1)], []):
            self.assertEqual(validate_chain('a'*64,0,entries)['status'],'BLOCKED')

    def test_tampering_refused(self):
        item=entry('a'*64,'b'*64,1)
        item['revision']['image_id']='sha256:'+'c'*64
        self.assertEqual(validate_chain('a'*64,0,[item])['status'],'BLOCKED')

    def test_malformed_refused(self):
        for entries in (None, [{}], [None]):
            self.assertEqual(validate_chain('a'*64,0,entries)['status'],'BLOCKED')
        self.assertEqual(validate_chain('a'*64,True,[entry('a'*64,'b'*64,1)])['status'],'BLOCKED')
