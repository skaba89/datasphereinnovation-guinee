import unittest
import copy
import json
from rec_inventory_diagnostics import diagnose

class InventoryDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.cid='b'*64
        self.before=dict(rec_id='a'*64,protected={self.cid:dict(image='sha256:'+'c'*64,
            name_sha256='d'*64,started_at='2026-01-01T00:00:00Z',status='running',running=True,
            restart_count=0,topology_sha256='e'*64)})
        self.after=copy.deepcopy(self.before)
    def run_diff(self):
        return diagnose(self.before,self.after,expected_old='a'*64,expected_new='a'*64)
    def test_stable(self):
        self.assertEqual(self.run_diff()['status'],'PASS')
    def test_redacted_changes(self):
        self.after['protected'][self.cid]['topology_sha256']='f'*64
        result=self.run_diff()
        self.assertEqual(result['status'],'BLOCKED')
        self.assertEqual(result['modified_fields'],[['topology_sha256']])
        self.assertNotIn(self.cid,json.dumps(result))
        self.assertFalse(result['operational_permit'])
    def test_removed(self):
        self.after['protected'].clear()
        self.assertEqual(self.run_diff()['removed_count'],1)
    def test_unknown_fields(self):
        self.after['protected'][self.cid]['secret']='never disclose'
        self.assertEqual(self.run_diff()['status'],'BLOCKED')
        self.assertNotIn('never disclose',json.dumps(self.run_diff()))
