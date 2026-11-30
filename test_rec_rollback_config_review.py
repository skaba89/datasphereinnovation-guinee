import unittest
from unittest.mock import patch
from rec_operational_journal_contract import prepare,propose
from rec_rollback_config_review import review

class RollbackConfigTests(unittest.TestCase):
    def test_image_only(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','ROLLBACK_REQUIRED'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        a=dict(services=dict(dsig=dict(image='old',volume='data')))
        b=dict(services=dict(dsig=dict(image='new',volume='data')))
        with patch('rec_rollback_config_review.manifest_config',side_effect=[a,b]):
            out=review(r,dict(release_id=r['source'],image_id='old'),b'{}',
                       dict(release_id=r['target'],image_id='new'),b'{ }',b'{ }',expected_head=r['head'])
        self.assertEqual(out['status'],'PASS')
        self.assertFalse(out['restore_database'])
        self.assertFalse(out['rollback_executed'])
