import os
import tempfile
import unittest
from pathlib import Path

import test_rec_registry_reader as fixtures
from test_rec_promotion_plan import raw
from rec_journal_evidence_binding import BoundPreparation
from rec_registry_cli import exclusive_lock
from rec_transaction_journal import Journal


class JournalBindingTests(unittest.TestCase):
    def setUp(self):
        fixture=fixtures.RegistryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f=fixture.fixture
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.lock=root/'global.lock'
        self.lock.touch(mode=0o600)
        self.directory=root/'journal'
        self.directory.mkdir(mode=0o700)
        self.owner=os.getuid()
        self.binding=BoundPreparation(registry=fixture.root,lock=self.lock,journal=self.directory,owner=self.owner)
        self.q=raw(self.f.local)
        self.ci=raw(self.f.ci)
        self.image=self.f.report
        self.pointer=fixture.root/'active.json'
        self.original=self.pointer.read_bytes()

    def prepare(self):
        return self.binding.prepare(self.f.b,self.q,self.ci,self.image)

    def review(self,result):
        return self.binding.review(result['transaction_id'],result['journal_head'],self.q,self.ci,self.image)

    def test_prepare_review(self):
        result=self.prepare()
        self.assertEqual(self.review(result)['status'],'PASS')
        with Journal(self.directory,self.owner) as journal:
            self.assertEqual(journal.read()['events'][0]['evidence_sha256'],result['binding_sha256'])
        self.assertEqual(self.pointer.read_bytes(),self.original)
        self.assertFalse(result['activation_executed'])

    def test_changed_evidence(self):
        result=self.prepare()
        self.ci=b'{}'
        self.assertEqual(self.review(result)['status'],'BLOCKED')

    def test_stale_head(self):
        result=self.prepare()
        result['journal_head']='0'*64
        self.assertEqual(self.review(result)['status'],'BLOCKED')

    def test_wrong_transaction(self):
        result=self.prepare()
        result['transaction_id']='0'*32
        self.assertEqual(self.review(result)['status'],'BLOCKED')

    def test_lock_busy(self):
        result=self.prepare()
        with exclusive_lock(self.lock,self.owner):
            self.assertEqual(self.review(result)['status'],'BLOCKED')

    def test_duplicate_prepare(self):
        self.prepare()
        with self.assertRaises(FileExistsError):
            self.prepare()

    def test_review_after_transition(self):
        result=self.prepare()
        with exclusive_lock(self.lock,self.owner), Journal(self.directory,self.owner) as journal:
            updated=journal.advance(result['transaction_id'],result['journal_head'],'BACKUP_VERIFIED','c'*64)
        self.assertEqual(self.review(result)['status'],'BLOCKED')
        result['journal_head']=updated['head']
        self.assertEqual(self.review(result)['status'],'PASS')

    def test_aborted_rejected(self):
        result=self.prepare()
        with exclusive_lock(self.lock,self.owner), Journal(self.directory,self.owner) as journal:
            updated=journal.advance(result['transaction_id'],result['journal_head'],'ABORTED','c'*64)
        result['journal_head']=updated['head']
        self.assertEqual(self.review(result)['status'],'BLOCKED')
