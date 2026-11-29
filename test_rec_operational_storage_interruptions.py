"""Fault injection in temporary directories only."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from rec_operational_journal_contract import prepare,validate
from rec_operational_journal_storage import Storage,NAME

class StorageInterruptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
    def advance(self,s):
        return s.advance(transaction_id=self.r['transaction_id'],expected_head=self.r['head'],state='AUTHORIZED',evidence_sha256='f'*64)
    def test_failure_before_replace_preserves_original(self):
        with Storage(self.root,owner=os.getuid()) as s:
            s.create(self.r)
            with patch('rec_operational_journal_storage.os.replace',side_effect=OSError('injected')):
                with self.assertRaises(OSError):
                    self.advance(s)
            self.assertEqual(s.read(),self.r)
            self.assertEqual(sorted(p.name for p in self.root.iterdir()),[NAME])
    def test_directory_fsync_failure_is_not_automatic_retry(self):
        with Storage(self.root,owner=os.getuid()) as s:
            s.create(self.r)
            original=os.fsync
            def sync(fd):
                if fd==s.fd:
                    raise OSError('injected directory sync failure')
                return original(fd)
            with patch('rec_operational_journal_storage.os.fsync',side_effect=sync):
                with self.assertRaises(OSError):
                    self.advance(s)
            # In-process observation only: after replacement the state is ambiguous
            # across power loss. Old head must not be reused.
            self.assertEqual(validate(s.read()),'AUTHORIZED')
            with self.assertRaises(ValueError):
                self.advance(s)
            self.assertFalse(s.read()['operational_permit'])
    def test_failure_before_create_preserves_absence(self):
        with Storage(self.root,owner=os.getuid()) as s:
            with patch('rec_operational_journal_storage.os.link',side_effect=OSError('injected')):
                with self.assertRaises(OSError):
                    s.create(self.r)
            self.assertFalse((self.root/NAME).exists())
            self.assertEqual(list(self.root.iterdir()),[])
