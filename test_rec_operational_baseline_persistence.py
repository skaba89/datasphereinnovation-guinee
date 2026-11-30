import unittest
from unittest.mock import Mock,patch
from rec_transaction_journal import digest
from rec_operational_journal_contract import prepare,propose
from rec_operational_baseline_persistence import record

class BaselinePersistenceTests(unittest.TestCase):
    def setUp(self):
        self.r=dict(transaction_id='a'*32,source='b'*40,target='c'*40,head='d'*64)
        self.baseline=dict(source_container_id='1'*64,source_started_at='time')
        self.b=dict(transaction_id='a'*32,source='b'*40,target='c'*40,journal_head='d'*64,
            protected_inventory_sha256=digest(self.baseline),source_container_id='1'*64,
            source_generation_sha256=digest(['1'*64,'time']))
        self.o=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256=digest(self.b))
        self.o=propose(self.o,expected_head=self.o['head'],state='AUTHORIZED',evidence_sha256='e'*64)
        self.j=Mock()
        self.j.read.return_value=self.r
        self.s=Mock()
        self.s.read.return_value=self.o
    def check(self,changed=False):
        with patch('rec_operational_baseline_persistence.validate',return_value='AUTHORIZED'),patch('rec_operational_baseline_persistence.capture',return_value=dict(self.baseline,source_started_at='changed') if changed else self.baseline),patch('rec_operational_baseline_persistence.persist',return_value={'status':'PASS'}) as p,patch('rec_operational_baseline_persistence.review',return_value={'status':'PASS'}):
            r=record(self.j,self.s,{},self.b,expected_head=self.o['head'])
            if changed:
                p.assert_not_called()
        self.assertFalse(r['operational_permit'])
        return r
    def test_nominal(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_changed_generation(self):
        self.assertEqual(self.check(changed=True)['status'],'BLOCKED')
