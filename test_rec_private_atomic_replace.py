import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from rec_registry_reader import sha
from rec_private_atomic_replace import replace

class PrivateAtomicReplaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.p=self.root/'active.json'
        self.p.write_bytes(b'old')
        self.p.chmod(0o600)
        self.fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)
    def run_replace(self,expected=None):
        return replace(self.fd,self.p.name,b'new',expected_sha256=expected or sha(b'old'),owner=os.getuid())
    def test_nominal(self):
        self.assertEqual(self.run_replace(),sha(b'new'))
        self.assertEqual(self.p.read_bytes(),b'new')
        self.assertEqual(self.p.stat().st_mode&0o777,0o600)
    def test_stale(self):
        with self.assertRaises(ValueError):
            self.run_replace('0'*64)
        self.assertEqual(self.p.read_bytes(),b'old')
    def test_interrupted_replace(self):
        with patch('rec_private_atomic_replace.os.replace',side_effect=OSError('injected')):
            with self.assertRaises(OSError):
                self.run_replace()
        self.assertEqual(self.p.read_bytes(),b'old')
        self.assertEqual(list(self.root.iterdir()),[self.p])
    def test_symlink(self):
        other=self.root/'other'
        other.write_bytes(b'old')
        self.p.unlink()
        self.p.symlink_to(other)
        with self.assertRaises(OSError):
            self.run_replace()
        self.assertEqual(other.read_bytes(),b'old')
