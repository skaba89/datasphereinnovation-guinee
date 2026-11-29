"""Join the real disposable pointer rehearsal and conservative diagnostic."""
import unittest
from rec_transaction_pointer_cycle import exercise
from rec_recovery_diagnostic_matrix import classify

class RecoveryCycleIntegrationTests(unittest.TestCase):
    def scenario(self,checkpoint,runtime):
        fixture=exercise(interrupt_at=checkpoint)
        report=dict(scope='recovery_runtime_position',status='BLOCKED',action='MANUAL_REQUIRED',
                    automatic_resume=False,rollback_executed=False,production_authorized=False,
                    observation_sha256='a'*64,journal_head='b'*64,
                    journal_state=fixture['journal_state'],pointer_position=fixture['pointer_position'],
                    runtime_position=runtime)
        result=classify(report)
        self.assertFalse(fixture['installed_registry_modified'])
        self.assertFalse(result['automatic_resume'])
        self.assertFalse(result['production_authorized'])
        return result
    def test_before_pointer_swap_runtime_target(self):
        self.assertEqual(self.scenario('before_replace','TARGET')['diagnosis'],'POINTER_RUNTIME_DIVERGENCE')
    def test_after_pointer_swap_requires_manual_review(self):
        self.assertEqual(self.scenario('after_replace','TARGET')['diagnosis'],'INTERRUPTED_REVIEW_REQUIRED')
    def test_committed_target_consistency(self):
        self.assertEqual(self.scenario(None,'TARGET')['diagnosis'],'TERMINAL_CONSISTENT')
    def test_committed_runtime_source_is_divergence(self):
        self.assertEqual(self.scenario(None,'SOURCE')['diagnosis'],'TERMINAL_DIVERGENCE')
