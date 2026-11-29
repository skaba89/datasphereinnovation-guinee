import unittest
from rec_recovery_diagnostic_matrix import classify

class RecoveryDiagnosticTests(unittest.TestCase):
    def report(self,state,pointer,runtime):
        return dict(scope='recovery_runtime_position',status='BLOCKED',action='MANUAL_REQUIRED',automatic_resume=False,rollback_executed=False,production_authorized=False,observation_sha256='a'*64,journal_head='b'*64,journal_state=state,pointer_position=pointer,runtime_position=runtime)
    def test_committed_target(self):
        self.assertEqual(classify(self.report('COMMITTED','TARGET','TARGET'))['diagnosis'],'TERMINAL_CONSISTENT')
    def test_interrupted_divergence(self):
        r=classify(self.report('VERIFYING','SOURCE','TARGET'))
        self.assertEqual(r['diagnosis'],'POINTER_RUNTIME_DIVERGENCE')
        self.assertFalse(r['automatic_resume'])
    def test_unknown_runtime(self):
        self.assertNotIn('diagnosis',classify(self.report('VERIFYING','SOURCE','UNKNOWN')))
    def test_rollback_divergence(self):
        self.assertEqual(classify(self.report('ROLLED_BACK','TARGET','TARGET'))['diagnosis'],'TERMINAL_DIVERGENCE')
