import unittest
from unittest.mock import patch
from rec_operational_journal_contract import prepare,propose
from rec_transaction_journal import digest
from rec_rollback_postcheck import review

class RollbackPostcheckTests(unittest.TestCase):
    def check(self,failed=False):
        b=dict(transaction_id='a'*32,source='b'*40,target='c'*40,authorized_head='d'*64,source_container_id='1'*64,containers={},resources={})
        h=digest(b)
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','ROLLBACK_REQUIRED'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256=h if state=='ACTIVATING' else 'f'*64)
        with patch('rec_rollback_postcheck.generation',return_value=('2'*64,'time')),patch('rec_rollback_postcheck.preflight',return_value={'status':'PASS'}),patch('rec_rollback_postcheck.containers',return_value=dict(status='PASS',snapshot={})),patch('rec_rollback_postcheck.resources',return_value=dict(status='PASS',snapshot={})),patch('rec_rollback_postcheck.compare_containers',return_value={'status':'PASS'}),patch('rec_rollback_postcheck.compare_resources',return_value={'status':'BLOCKED' if failed else 'PASS'}):
            out=review(r,dict(release_id=r['source']),b'config',b'config',b,expected_head=r['head'],expected_baseline_sha256=h)
        self.assertFalse(out['rollback_executed'])
        self.assertFalse(out['volume_data_integrity_verified'])
        return out
    def test_nominal(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_resource_change(self):
        self.assertEqual(self.check(failed=True)['status'],'BLOCKED')
