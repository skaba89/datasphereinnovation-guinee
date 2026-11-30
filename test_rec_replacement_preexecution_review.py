import unittest
from unittest.mock import Mock,patch
from rec_registry_reader import sha
from rec_transaction_journal import digest
from rec_replacement_preexecution_review import review

class ReplacementPreexecutionTests(unittest.TestCase):
    def check(self,changed=False):
        s=Mock()
        s.read.return_value=dict(source='a',target='b')
        reg=Mock()
        reg.active.return_value=({'active_release':'a'},b'pointer')
        reg.release.side_effect=lambda key: ({'release_id':key},key.encode())
        g=('1'*64,'time')
        with patch('rec_replacement_preexecution_review.config_review',return_value={'status':'PASS'}),patch('rec_replacement_preexecution_review.image_review',return_value={'status':'PASS'}),patch('rec_replacement_preexecution_review.replacement_review',return_value={'status':'PASS'}),patch('rec_replacement_preexecution_review.generation',side_effect=[g,('2'*64,'time') if changed else g]):
            r=review(s,reg,b'a',expected_head='f'*64,expected_source_generation_sha256=digest(list(g)),expected_target_sha256=sha(b'b'))
        self.assertFalse(r['operational_permit'])
        return r
    def test_stable(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_changed_generation(self):
        self.assertEqual(self.check(changed=True)['status'],'BLOCKED')
