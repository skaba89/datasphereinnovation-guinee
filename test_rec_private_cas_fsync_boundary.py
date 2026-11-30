import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from rec_private_atomic_replace import replace
from rec_registry_reader import sha

class CASFsyncBoundaryTests(unittest.TestCase):
    def test_after_replace_no_stale_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'active.json'
            p.write_bytes(b'old')
            p.chmod(0o600)
            fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
            try:
                real=os.fsync
                def sync(child):
                    if child==fd:
                        raise OSError('injected directory sync failure')
                    return real(child)
                with patch('rec_private_atomic_replace.os.fsync',side_effect=sync):
                    with self.assertRaises(OSError):
                        replace(fd,p.name,b'new',expected_sha256=sha(b'old'),owner=os.getuid())
                self.assertEqual(p.read_bytes(),b'new')
                with self.assertRaises(ValueError):
                    replace(fd,p.name,b'new',expected_sha256=sha(b'old'),owner=os.getuid())
                self.assertEqual(list(Path(folder).iterdir()),[p])
            finally:
                os.close(fd)
