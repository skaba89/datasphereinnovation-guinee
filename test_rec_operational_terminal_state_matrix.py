import unittest
from rec_operational_journal_contract import prepare,propose,validate,TRANSITIONS

class TerminalStateMatrixTests(unittest.TestCase):
    def test_all_forbidden_transitions(self):
        root=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,
                     rehearsal_head='d'*64,evidence_sha256='e'*64)
        def walk(r):
            state=validate(r)
            for next_state in TRANSITIONS:
                with self.subTest(state=state,next_state=next_state):
                    if next_state in TRANSITIONS[state]:
                        updated=propose(r,expected_head=r['head'],state=next_state,evidence_sha256='f'*64)
                        self.assertEqual(validate(updated),next_state)
                        self.assertEqual(validate(r),state)
                        walk(updated)
                    else:
                        with self.assertRaises(ValueError):
                            propose(r,expected_head=r['head'],state=next_state,evidence_sha256='f'*64)
        walk(root)
