import unittest
from unittest.mock import patch,MagicMock
from pathlib import Path
from rec_dynamic_monitor import sample

class MonitorTerminalPointerTests(unittest.TestCase):
    def scenario(self,state,revision):
        store=MagicMock()
        store.active.return_value=({'active_release':revision},b'pointer')
        store.release.return_value=({},b'config')
        with patch('rec_dynamic_monitor.exclusive_lock'), patch('rec_dynamic_monitor.Registry') as reg, patch('rec_dynamic_monitor.Journal') as journal, patch('rec_dynamic_monitor.validate',return_value=state), patch('rec_dynamic_monitor.os.open',return_value=1), patch('rec_dynamic_monitor.os.close'), patch('rec_dynamic_monitor.checked_dir'), patch('rec_dynamic_monitor.read_private',return_value=b'config'), patch('rec_dynamic_monitor.preflight',return_value={'status':'PASS','checks':{}}):
            reg.return_value.__enter__.return_value=store
            journal.return_value.__enter__.return_value.read.return_value={'source':'a','target':'b'}
            return sample(registry='r',lock='l',journal_path=Path('j'))
    def test_committed_target(self):
        self.assertTrue(self.scenario('COMMITTED','b')['checks']['journal'])
    def test_committed_source_rejected(self):
        self.assertFalse(self.scenario('COMMITTED','a')['checks']['journal'])
    def test_rollback_source(self):
        self.assertTrue(self.scenario('ROLLED_BACK','a')['checks']['journal'])
    def test_rollback_target_rejected(self):
        self.assertFalse(self.scenario('ROLLED_BACK','b')['checks']['journal'])
