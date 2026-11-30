import unittest
from unittest.mock import patch
from rec_operational_journal_contract import prepare,propose
from rec_transaction_journal import digest
from rec_rollback_generation_review import review

class RollbackGenerationTests(unittest.TestCase):
    def setUp(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','ROLLBACK_REQUIRED'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        self.r=r
        self.g=('1'*64,'time')
        self.e=dict(journal_head=r['head'],source=r['source'],target=r['target'],
            source_image='a',target_image='b',generation_sha256=digest(list(self.g)))
    def check(self,changed=False):
        with patch('rec_rollback_generation_review.generation',side_effect=[self.g,('2'*64,'time') if changed else self.g]),patch('rec_rollback_generation_review.contract',return_value={'status':'PASS'}):
            r=review(self.r,dict(release_id='b'*40,image_id='a'),dict(release_id='c'*40,image_id='b'),
                     self.e,expected=self.e.copy(),expected_head=self.r['head'])
        self.assertFalse(r['rollback_executed'])
        return r
    def test_stable(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_changed(self):
        self.assertEqual(self.check(changed=True)['status'],'BLOCKED')
