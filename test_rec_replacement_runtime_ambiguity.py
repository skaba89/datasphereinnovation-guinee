import unittest
from unittest.mock import Mock
from rec_replacement_runner_fixture import COMMAND,exercise
from rec_transaction_journal import digest

class ReplacementAmbiguityTests(unittest.TestCase):
    def plan(self):
        return dict(status='PASS',scope='rec_replacement_plan_only',operational_permit=False,
                    production_authorized=False,activation_executed=False,preserve_volume=True,
                    command_plan=list(COMMAND),command_plan_sha256=digest(list(COMMAND)))
    def test_flags_and_extra_argument(self):
        for key in ('operational_permit','production_authorized','activation_executed'):
            p=self.plan()
            p[key]=True
            f=Mock()
            self.assertEqual(exercise(p,fixture_executor=f)['status'],'BLOCKED')
            f.assert_not_called()
        p=self.plan()
        p['command_plan'].append('--remove-orphans')
        p['command_plan_sha256']=digest(p['command_plan'])
        f=Mock()
        self.assertEqual(exercise(p,fixture_executor=f)['status'],'BLOCKED')
        f.assert_not_called()
    def test_executor_cannot_change_constant(self):
        p=self.plan()
        def fixture(args):
            args.clear()
        self.assertEqual(exercise(p,fixture_executor=fixture)['status'],'PASS')
        self.assertEqual(p['command_plan'],list(COMMAND))
