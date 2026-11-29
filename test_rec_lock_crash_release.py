import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path
from rec_registry_cli import exclusive_lock

def holder(path,owner,conn):
    with exclusive_lock(Path(path),owner):
        conn.send('LOCKED')
        conn.recv()

class CrashReleaseTests(unittest.TestCase):
    def test_kernel_releases_lock_after_kill(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'global.lock'
            path.touch(mode=0o600)
            inode=path.stat().st_ino
            ctx=multiprocessing.get_context('spawn')
            parent,child=ctx.Pipe()
            p=ctx.Process(target=holder,args=(str(path),os.getuid(),child))
            p.start()
            child.close()
            try:
                self.assertTrue(parent.poll(15))
                self.assertEqual(parent.recv(),'LOCKED')
                with self.assertRaises(BlockingIOError):
                    with exclusive_lock(path,os.getuid()):
                        self.fail('concurrent acquisition')
                p.kill()
                p.join(15)
                self.assertFalse(p.is_alive())
                self.assertNotEqual(p.exitcode,0)
                with exclusive_lock(path,os.getuid()):
                    self.assertEqual(path.stat().st_ino,inode)
            finally:
                parent.close()
                if p.is_alive():
                    p.kill()
                    p.join(5)
