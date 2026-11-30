import unittest
from unittest.mock import Mock,patch
from rec_operational_journal_contract import prepare,propose
from rec_rollback_terminal_boundary import close
from rec_registry_reader import sha

class RollbackTerminalTests(unittest.TestCase):
    def test_wrong_pointer_blocks(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','ROLLBACK_REQUIRED'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        s,reg=Mock(),Mock()
        s.read.return_value=r
        reg.active.return_value=({'active_release':r['target']},b'pointer')
        with patch('rec_rollback_terminal_boundary.read_private') as read:
            out=close(s,reg,0,{},expected_head=r['head'],expected_baseline_sha256='f'*64,
                      expected_business_sha256='1'*64,expected_pointer_sha256=sha(b'pointer'))
        self.assertEqual(out['status'],'BLOCKED')
        self.assertFalse(out['operational_permit'])
        read.assert_not_called()
        s.advance.assert_not_called()
