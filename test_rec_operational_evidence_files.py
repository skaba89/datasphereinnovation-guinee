import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from rec_operational_evidence_files import review,NAMES

class EvidenceFilesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.expected={}
        for n in NAMES:
            p=self.root/n
            p.write_bytes(n.encode())
            p.chmod(0o600)
            self.expected[n]=hashlib.sha256(n.encode()).hexdigest()
    def run_review(self):
        return review(self.root,expected=self.expected,owner=os.getuid())
    def test_nominal(self):
        r=self.run_review()
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['live_state_verified'])
    def test_tamper(self):
        (self.root/NAMES[0]).write_bytes(b'changed')
        self.assertEqual(self.run_review()['status'],'BLOCKED')
    def test_permission(self):
        (self.root/NAMES[0]).chmod(0o644)
        self.assertEqual(self.run_review()['status'],'BLOCKED')
    def test_symlink(self):
        p=self.root/NAMES[0]
        p.unlink()
        p.symlink_to(self.root/NAMES[1])
        self.assertEqual(self.run_review()['status'],'BLOCKED')
