import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_rec_registry_reader as registry_fixture
import test_rec_live_preflight as runtime_fixture
import test_rec_backup_receipt_generation as backup_fixture
from test_rec_promotion_plan import raw
from rec_journal_evidence_binding import BoundPreparation
from rec_backup_journal_gate import bind
from rec_transaction_journal import Journal


class BackupJournalGateTests(unittest.TestCase):
    def setUp(self):
        self.reg=registry_fixture.RegistryTests()
        self.reg.setUp()
        self.addCleanup(self.reg.doCleanups)
        self.runtime=runtime_fixture.LivePreflightTests()
        self.runtime.setUp()
        self.backup=backup_fixture.ReceiptGenerationTests()
        self.backup.setUp()
        self.addCleanup(self.backup.doCleanups)
        self.f=self.reg.fixture
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.lock=root/'global.lock'
        self.lock.touch(mode=0o600)
        self.journal=root/'journal'
        self.journal.mkdir(mode=0o700)
        self.canonical=root/'approved.json'
        self.canonical.write_bytes(self.f.before)
        self.canonical.chmod(0o600)
        self.owner=os.getuid()
        self.q=raw(self.f.local)
        self.ci=raw(self.f.ci)
        self.prepared=BoundPreparation(registry=self.reg.root,lock=self.lock,journal=self.journal,owner=self.owner).prepare(self.f.b,self.q,self.ci,self.f.report)

    def run_gate(self):
        result=bind(registry=self.reg.root,lock=self.lock,journal=self.journal,
            transaction_id=self.prepared['transaction_id'],expected_head=self.prepared['journal_head'],
            qualification=self.q,ci=self.ci,image=self.f.report,archive=self.backup.archive,
            active=self.backup.active,served=self.backup.served,canonical_path=self.canonical,
            owner=self.owner,invoke=self.runtime.invoke)
        self.assertFalse(result['activation_executed'])
        self.assertFalse(result['archive_provenance_authenticated'])
        return result

    def state(self):
        with Journal(self.journal,self.owner) as journal:
            return journal.read()['events'][-1]['state']

    def test_nominal(self):
        result=self.run_gate()
        self.assertEqual(result['status'],'PASS')
        self.assertEqual(result['receipt']['container_id'],self.runtime.rec['Id'])
        self.assertEqual(self.state(),'BACKUP_VERIFIED')
        self.assertEqual(self.run_gate()['status'],'BLOCKED')

    def test_wrong_image(self):
        self.runtime.rec['Image']='sha256:'+'1'*64
        self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual(self.state(),'PREPARED')

    def test_replacement(self):
        self.runtime.replace=True
        self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual(self.state(),'PREPARED')

    def test_prod_running(self):
        self.runtime.prod['State']['Status']='running'
        self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual(self.state(),'PREPARED')

    def test_bad_archive(self):
        self.backup.archive.write_bytes(b'invalid')
        self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual(self.state(),'PREPARED')

    def test_changed_evidence(self):
        self.ci=b'{}'
        self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual(self.state(),'PREPARED')

    def test_config_drift(self):
        self.canonical.write_bytes(b'changed')
        self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual(self.state(),'PREPARED')

    def test_restart_during_verification(self):
        from rec_backup_receipt_generation import generate
        def restarted(*args,**kwargs):
            proof=generate(*args,**kwargs)
            self.runtime.rec['State']['StartedAt']='restarted'
            return proof
        with patch('rec_backup_journal_gate.generate',side_effect=restarted):
            self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual(self.state(),'PREPARED')
