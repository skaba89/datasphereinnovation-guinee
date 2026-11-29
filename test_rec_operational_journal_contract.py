import unittest
import copy
from rec_operational_journal_contract import prepare,propose,validate

class OperationalJournalContractTests(unittest.TestCase):
    def setUp(self):
        self.r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
    def next(self,r,state):
        return propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
    def test_nominal_contract_only(self):
        r=self.r
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING','COMMITTED'):
            r=self.next(r,state)
            self.assertEqual(validate(r),state)
            self.assertFalse(r['operational_permit'])
            self.assertFalse(r['activation_executed'])
        self.assertEqual(validate(self.r),'PREPARED')
    def test_skip_and_stale(self):
        with self.assertRaises(ValueError):
            self.next(self.r,'ACTIVATING')
        with self.assertRaises(ValueError):
            propose(self.r,expected_head='0'*64,state='AUTHORIZED',evidence_sha256='f'*64)
    def test_tamper(self):
        r=copy.deepcopy(self.r)
        r['events'][0]['evidence_sha256']='0'*64
        with self.assertRaises(ValueError):
            validate(r)
    def test_rollback(self):
        r=self.r
        for state in ('AUTHORIZED','ACTIVATING','ROLLBACK_REQUIRED','ROLLED_BACK'):
            r=self.next(r,state)
        with self.assertRaises(ValueError):
            self.next(r,'AUTHORIZED')
