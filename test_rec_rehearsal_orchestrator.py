import base64
import hashlib
import os
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import test_rec_registry_reader as fixtures
from test_rec_promotion_plan import raw
from rec_registry_cli import exclusive_lock
from rec_approval_replay import initialize,FILENAME
from rec_signed_approval import PURPOSE
from prod_authorization import canonical
from rec_rehearsal_orchestrator import Rehearsal


class RehearsalTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.RegistryTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f=self.fixture.fixture
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        lock=root/'global.lock'
        lock.touch(mode=0o600)
        directory=root/'journal'
        directory.mkdir(mode=0o700)
        ledger=root/FILENAME
        initialize(ledger)
        self.orch=Rehearsal(registry=self.fixture.root,lock=lock,journal=directory,
                           ledger=ledger,owner=os.getuid())
        self.pointer=(self.fixture.root/'active.json').read_bytes()
        self.runtime=dict(status='PASS',scope='synthetic_rehearsal',
                          checks=dict.fromkeys(('identity','health','isolation','networks','mounts','prod_locked'),True))
        self.key=Ed25519PrivateKey.generate()
        self.public=self.key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        self.pin=hashlib.sha256(self.public).hexdigest()
        self.nonce='9'*64

    def prepare(self):
        return self.orch.prepare(self.f.b,raw(self.f.local),raw(self.f.ci),self.f.report,runtime_report=self.runtime)

    def backup(self,record):
        self.receipt=dict(schema_version=1,environment='REC',transaction_id=record['transaction_id'],
            source=record['source'],target=record['target'],image_id=self.f.active['image_id'],
            container_id='a'*64,started_at='synthetic-start',archive_sha256='b'*64,
            encrypted=True,restore_verified=True,cleanup_verified=True,
            production_authorized=False,startup_authorized=False,activation_executed=False)
        return self.orch.backup(self.receipt,container_id='a'*64,started_at='synthetic-start',archive_sha256='b'*64)

    def envelope(self,record):
        now=datetime.now(timezone.utc)
        p=dict(schema=1,purpose=PURPOSE,environment='REC',transaction_id=record['transaction_id'],
               source=record['source'],target=record['target'],image_id=self.f.candidate['image_id'],
               config_sha256=self.f.candidate['configuration_sha256'],backup_sha256=self.receipt['archive_sha256'],
               evidence_sha256=record['events'][0]['evidence_sha256'],journal_head=record['head'],nonce=self.nonce,
               issued_at=(now-timedelta(seconds=1)).strftime('%Y-%m-%dT%H:%M:%SZ'),
               expires_at=(now+timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M:%SZ'))
        return dict(payload=p,signature=base64.b64encode(self.key.sign(canonical(p))).decode())

    def approve(self,envelope):
        return self.orch.approve(envelope,self.public,approved_pin=self.pin,receipt=self.receipt,nonce=self.nonce)

    def test_complete_rehearsal(self):
        record=self.backup(self.prepare())
        self.approve(self.envelope(record))
        result=self.orch.finish(synthetic_checks=self.runtime)
        self.assertEqual(result['state'],'COMMITTED')
        self.assertFalse(result['activation_executed'])
        self.assertFalse(result['live_state_verified'])
        self.assertEqual((self.fixture.root/'active.json').read_bytes(),self.pointer)

    def test_bad_runtime(self):
        self.runtime['checks']['health']=False
        with self.assertRaises(ValueError):
            self.prepare()

    def test_lock_contention(self):
        with exclusive_lock(self.orch.lock,os.getuid()):
            with self.assertRaises(BlockingIOError):
                self.prepare()

    def test_finish_without_approval(self):
        self.backup(self.prepare())
        with self.assertRaises(ValueError):
            self.orch.finish(synthetic_checks=self.runtime)

    def test_receipt_changed(self):
        record=self.backup(self.prepare())
        envelope=self.envelope(record)
        self.receipt['archive_sha256']='c'*64
        with self.assertRaises(ValueError):
            self.approve(envelope)

    def test_crash_after_nonce_consumption(self):
        record=self.backup(self.prepare())
        envelope=self.envelope(record)
        with patch('rec_rehearsal_orchestrator.Journal.advance',side_effect=OSError('synthetic crash')):
            with self.assertRaises(OSError):
                self.approve(envelope)
        with self.assertRaises(ValueError):
            self.approve(envelope)
        result=self.orch.recovery()
        self.assertEqual(result['state'],'BACKUP_VERIFIED')
        self.assertFalse(result['automatic_resume'])

    def test_duplicate_prepare(self):
        self.prepare()
        with self.assertRaises(FileExistsError):
            self.prepare()
