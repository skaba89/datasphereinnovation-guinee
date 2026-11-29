"""Exercise the real cooperative lock in private temporary directories."""
import os
import tempfile
import unittest
from pathlib import Path
from rec_registry_cli import exclusive_lock

class OperationalLockTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'global.lock'
        fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        os.close(fd)
    def test_contention_and_release(self):
        with exclusive_lock(self.path,os.getuid()):
            with self.assertRaises(BlockingIOError):
                with exclusive_lock(self.path,os.getuid()):
                    self.fail('second lock acquired')
        with exclusive_lock(self.path,os.getuid()):
            pass
    def test_exception_releases_lock(self):
        with self.assertRaises(RuntimeError):
            with exclusive_lock(self.path,os.getuid()):
                raise RuntimeError('injected')
        with exclusive_lock(self.path,os.getuid()):
            pass
    def test_unsafe_permissions(self):
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            with exclusive_lock(self.path,os.getuid()):
                self.fail('unsafe lock acquired')
    def test_symlink_rejected(self):
        self.path.unlink()
        target=self.path.parent/'other'
        target.write_bytes(b'unchanged')
        self.path.symlink_to(target)
        with self.assertRaises(OSError):
            with exclusive_lock(self.path,os.getuid()):
                self.fail('symlink lock acquired')
        self.assertEqual(target.read_bytes(),b'unchanged')
