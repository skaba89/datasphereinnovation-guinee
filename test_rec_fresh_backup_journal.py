import hashlib
import os
import unittest
from unittest.mock import patch
from rec_fresh_backup_journal import bind
import test_rec_backup_journal_gate as fixtures


class FreshBackupJournalTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.BackupJournalGateTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.root=self.f.lock.parent/'backups'
        self.root.mkdir(mode=0o700)
        self.raw=b'synthetic encrypted archive'
        self.proof=dict(status='PASS',scope='pinned_container_backup_capture',
            container_id=self.f.runtime.rec['Id'],started_at=self.f.runtime.rec['State']['StartedAt'],
            image_id=self.f.f.active['image_id'],archive_sha256=hashlib.sha256(self.raw).hexdigest(),
            restore_verified=True,cleanup_verified=True,signed_attestation=False,
            activation_executed=False,production_authorized=False,startup_authorized=False)
        self.dest=self.root/self.f.prepared['transaction_id']

    def run_gate(self):
        f=self.f
        return bind(registry=f.reg.root,lock=f.lock,journal=f.journal,backup_root=self.root,
            transaction_id=f.prepared['transaction_id'],expected_head=f.prepared['journal_head'],
            qualification=f.q,ci=f.ci,image=f.f.report,canonical_path=f.canonical,
            owner=f.owner,invoke=f.runtime.invoke)

    def test_persist_then_transition(self):
        with patch('rec_fresh_backup_journal.capture',return_value=(self.raw,self.proof)):
            result=self.run_gate()
        self.assertEqual(result['status'],'PASS')
        self.assertFalse(result['activation_executed'])
        self.assertEqual(self.f.state(),'BACKUP_VERIFIED')
        self.assertEqual((self.dest/'archive.dsigbak').read_bytes(),self.raw)
        self.assertEqual({p.name for p in self.dest.iterdir()},
                         {'archive.dsigbak','receipt.json','provenance.json'})
        self.assertTrue(all(p.stat().st_mode & 0o777==0o600 for p in self.dest.iterdir()))

    def test_existing_transaction_preserved(self):
        self.dest.mkdir(mode=0o700)
        sentinel=self.dest/'archive.dsigbak'
        sentinel.write_bytes(b'keep')
        with patch('rec_fresh_backup_journal.capture') as capture:
            self.assertEqual(self.run_gate()['status'],'BLOCKED')
            capture.assert_not_called()
        self.assertEqual(sentinel.read_bytes(),b'keep')
        self.assertEqual(self.f.state(),'PREPARED')

    def test_bad_hash(self):
        self.proof['archive_sha256']='0'*64
        with patch('rec_fresh_backup_journal.capture',return_value=(self.raw,self.proof)):
            self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual(self.f.state(),'PREPARED')

    def test_capture_failure(self):
        with patch('rec_fresh_backup_journal.capture',side_effect=OSError('synthetic')):
            self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual(self.f.state(),'PREPARED')

    def test_journal_failure_preserves_backup(self):
        with patch('rec_fresh_backup_journal.capture',return_value=(self.raw,self.proof)), patch('rec_fresh_backup_journal.Journal.advance',side_effect=OSError('synthetic')):
            self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual((self.dest/'archive.dsigbak').read_bytes(),self.raw)
        self.assertEqual(self.f.state(),'PREPARED')

    def test_restart_blocks_transition(self):
        def restart(*args,**kwargs):
            self.f.runtime.rec['State']['StartedAt']='restart'
            return self.raw,self.proof
        with patch('rec_fresh_backup_journal.capture',side_effect=restart):
            self.assertEqual(self.run_gate()['status'],'BLOCKED')
        self.assertEqual(self.f.state(),'PREPARED')
