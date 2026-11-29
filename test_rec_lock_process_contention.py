import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path
from rec_registry_cli import exclusive_lock

def contender(path,owner,conn):
    try:
        with exclusive_lock(Path(path),owner):
            conn.send('ACQUIRED')
    except BlockingIOError:
        conn.send('BUSY')
    finally:
        conn.close()

class ProcessLockTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'global.lock'
        self.path.touch(mode=0o600)
    def attempt(self):
        ctx=multiprocessing.get_context('spawn')
        receive,send=ctx.Pipe(duplex=False)
        p=ctx.Process(target=contender,args=(str(self.path),os.getuid(),send))
        p.start()
        send.close()
        try:
            self.assertTrue(receive.poll(15))
            value=receive.recv()
            p.join(15)
            self.assertEqual(p.exitcode,0)
            return value
        finally:
            receive.close()
            if p.is_alive():
                p.terminate()
                p.join(5)
    def test_other_process_blocked_then_released(self):
        with exclusive_lock(self.path,os.getuid()):
            self.assertEqual(self.attempt(),'BUSY')
        self.assertEqual(self.attempt(),'ACQUIRED')
    def test_inode_preserved(self):
        inode=self.path.stat().st_ino
        self.assertEqual(self.attempt(),'ACQUIRED')
        self.assertEqual(self.path.stat().st_ino,inode)
