import unittest
from unittest.mock import patch
from rec_authorized_candidate_qualification import qualify

class AuthorizedQualificationTests(unittest.TestCase):
    def scenario(self,cleanup=True,state='AUTHORIZED'):
        record=dict(head='h',source='a',target='b',transaction_id='t')
        proof=dict(status='PASS',scope='isolated_consolidated_lifecycle',cleanup_independently_verified=cleanup,manual_review_required=False,operational_permit=False,production_authorized=False,activation_executed=False)
        with patch('rec_authorized_candidate_qualification.exclusive_lock'), patch('rec_authorized_candidate_qualification.Registry') as reg, patch('rec_authorized_candidate_qualification.Journal') as j, patch('rec_authorized_candidate_qualification.validate',return_value=state), patch('rec_authorized_candidate_qualification.execute',return_value=proof) as execute:
            store=reg.return_value.__enter__.return_value
            store.active.return_value=({'active_release':'a'},b'pointer')
            store.release.side_effect=lambda r: ({'release_id':r},b'config')
            j.return_value.__enter__.return_value.read.return_value=record
            result=qualify(registry='r',lock='l',journal='j',expected_head='h')
            if state!='AUTHORIZED':
                execute.assert_not_called()
            j.return_value.__enter__.return_value.advance.assert_not_called()
            return result
    def test_qualified_candidate(self):
        self.assertEqual(self.scenario()['status'],'PASS')
    def test_cleanup_required(self):
        self.assertEqual(self.scenario(False)['status'],'BLOCKED')
    def test_wrong_state(self):
        self.assertEqual(self.scenario(state='PREPARED')['status'],'BLOCKED')
