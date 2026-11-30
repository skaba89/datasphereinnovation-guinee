import os
import tempfile
import unittest
from pathlib import Path
from rec_registry_reader import read_private,decode,checked_dir,LIMIT

class PrivateRegistrySecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)
    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            decode(b'{"environment":"REC","environment":"PROD"}')
    def test_fifo_rejected(self):
        os.mkfifo(self.root/'fifo',0o600)
        with self.assertRaises(ValueError):
            read_private(self.fd,'fifo',os.getuid())
    def test_hardlink_rejected(self):
        p=self.root/'file'
        p.write_bytes(b'private')
        p.chmod(0o600)
        os.link(p,self.root/'alias')
        with self.assertRaises(ValueError):
            read_private(self.fd,'file',os.getuid())
    def test_large_file(self):
        p=self.root/'large'
        with p.open('wb') as f:
            f.truncate(LIMIT+1)
        p.chmod(0o600)
        with self.assertRaises(ValueError):
            read_private(self.fd,'large',os.getuid())
    def test_directory_permissions(self):
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):
            checked_dir(self.fd,os.getuid())
        self.root.chmod(0o700)
