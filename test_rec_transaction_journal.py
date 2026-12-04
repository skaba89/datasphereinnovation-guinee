import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rec_transaction_journal import Journal, validate, canonical, NAME, append


class JournalTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.root.chmod(0o700)
        self.source, self.target, self.evidence = 'a'*40, 'b'*40, 'c'*64

    def journal(self):
        return Journal(self.root,owner=os.getuid())

    def prepare(self,j):
        return j.prepare(self.source,self.target,self.evidence)

    def step(self,j,r,state):
        return j.advance(r['transaction_id'],r['head'],state,self.evidence)

    def test_nominal(self):
        with self.journal() as j:
            r = self.prepare(j)
            for state in ('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','VERIFYING','COMMITTED'):
                r = self.step(j,r,state)
            self.assertEqual(validate(j.read()),'COMMITTED')
            self.assertFalse(r['activation_executed'])

    def test_skip_backup_refused(self):
        with self.journal() as j:
            r = self.prepare(j)
            with self.assertRaises(ValueError):
                self.step(j,r,'AUTHORIZED')
            self.assertEqual(j.read(),r)

    def test_rejected_transition_preserves_in_memory_record(self):
        with self.journal() as j:
            record = self.prepare(j)
            before = canonical(record)
            events = record['events']
            with self.assertRaises(ValueError):
                append(record,'AUTHORIZED',self.evidence)
            self.assertEqual(canonical(record),before)
            self.assertIs(record['events'],events)
            self.assertEqual(j.read(),record)
            self.assertIs(append(record,'BACKUP_VERIFIED',self.evidence),record)
            self.assertEqual(validate(record),'BACKUP_VERIFIED')

    def test_duplicate_operation(self):
        with self.journal() as j:
            r = self.prepare(j)
            with self.assertRaises(FileExistsError):
                self.prepare(j)
            self.assertEqual(j.read(),r)

    def test_stale_head(self):
        with self.journal() as j:
            r = self.prepare(j)
            self.step(j,r,'BACKUP_VERIFIED')
            with self.assertRaises(ValueError):
                self.step(j,r,'ABORTED')

    def test_recovery_before_activation(self):
        with self.journal() as j:
            self.prepare(j)
        with self.journal() as j:
            self.assertEqual(j.recovery()['action'],'REVALIDATE_OR_ABORT')

    def test_recovery_after_activation_marker(self):
        with self.journal() as j:
            r = self.prepare(j)
            for state in ('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'):
                r = self.step(j,r,state)
        with self.journal() as j:
            self.assertEqual(j.recovery()['action'],'INSPECT_RUNTIME_MANUALLY')

    def test_rollback_rehearsal(self):
        with self.journal() as j:
            r = self.prepare(j)
            for state in ('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','ROLLBACK_REQUIRED','ROLLED_BACK'):
                r = self.step(j,r,state)
            self.assertEqual(j.recovery()['action'],'ARCHIVE_REVIEW_REQUIRED')

    def test_manual_block(self):
        with self.journal() as j:
            r = self.prepare(j)
            for state in ('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','MANUAL_REQUIRED'):
                r = self.step(j,r,state)
            with self.assertRaises(ValueError):
                self.step(j,r,'COMMITTED')

    def test_tampering(self):
        with self.journal() as j:
            r = self.prepare(j)
            r['events'][0]['evidence_sha256']='d'*64
            (self.root/NAME).write_bytes(canonical(r))
            with self.assertRaises(ValueError):
                j.read()

    def test_prod_refused(self):
        with self.journal() as j:
            r = self.prepare(j)
            r['production_authorized']=True
            with self.assertRaises(ValueError):
                validate(r)

    def test_interrupted_replace_preserves_record(self):
        with self.journal() as j:
            r = self.prepare(j)
            with patch('rec_transaction_journal.os.replace',side_effect=OSError('synthetic')):
                with self.assertRaises(OSError):
                    self.step(j,r,'BACKUP_VERIFIED')
            self.assertEqual(j.read(),r)
            self.assertEqual(list(self.root.iterdir()),[self.root/NAME])

    def test_bad_evidence(self):
        with self.journal() as j:
            with self.assertRaises(ValueError):
                j.prepare(self.source,self.target,'bad')
            self.assertFalse((self.root/NAME).exists())
