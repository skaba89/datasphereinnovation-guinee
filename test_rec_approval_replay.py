import base64
import hashlib
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from prod_authorization import canonical
from rec_signed_approval import PURPOSE
from rec_approval_replay import initialize, consume, FILENAME


class ReplayTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/FILENAME
        initialize(self.path)
        self.key=Ed25519PrivateKey.generate()
        self.public=self.key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        self.pin=hashlib.sha256(self.public).hexdigest()
        self.expected=dict(transaction_id='a'*32,source='b'*40,target='c'*40,
            image_id='sha256:'+'d'*64,config_sha256='e'*64,backup_sha256='f'*64,
            evidence_sha256='1'*64,journal_head='2'*64,nonce='3'*64)
        now=datetime.now(timezone.utc)
        self.payload=dict(self.expected,schema=1,purpose=PURPOSE,environment='REC',
            issued_at=(now-timedelta(seconds=5)).strftime('%Y-%m-%dT%H:%M:%SZ'),
            expires_at=(now+timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M:%SZ'))

    def use(self):
        envelope=dict(payload=self.payload.copy(),
                      signature=base64.b64encode(self.key.sign(canonical(self.payload))).decode())
        result=consume(self.path,envelope,self.public,approved_pin=self.pin,expected=self.expected)
        for flag in ('activation_authorized','activation_executed','startup_authorized','production_authorized'):
            self.assertIs(result[flag],False)
        return result

    def test_single_use_across_connections(self):
        self.assertTrue(self.use()['nonce_consumed'])
        self.assertFalse(self.use()['nonce_consumed'])

    def test_concurrent_consumption(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _: self.use(),range(4)))
        self.assertEqual(sum(r['nonce_consumed'] for r in results),1)

    def test_new_nonce_same_transaction(self):
        self.assertTrue(self.use()['nonce_consumed'])
        self.payload['nonce']=self.expected['nonce']='4'*64
        self.assertFalse(self.use()['nonce_consumed'])

    def test_new_transaction_same_nonce(self):
        self.assertTrue(self.use()['nonce_consumed'])
        self.payload['transaction_id']=self.expected['transaction_id']='4'*32
        self.assertFalse(self.use()['nonce_consumed'])

    def test_distinct_transaction(self):
        self.assertTrue(self.use()['nonce_consumed'])
        self.payload['nonce']=self.expected['nonce']='4'*64
        self.payload['transaction_id']=self.expected['transaction_id']='4'*32
        self.assertTrue(self.use()['nonce_consumed'])

    def test_no_reinitialize(self):
        with self.assertRaises(FileExistsError):
            initialize(self.path)

    def test_missing_ledger(self):
        self.path.unlink()
        self.assertFalse(self.use()['nonce_consumed'])
        self.assertFalse(self.path.exists())

    def test_bad_mode(self):
        self.path.chmod(0o644)
        self.assertFalse(self.use()['nonce_consumed'])

    def test_symlink(self):
        other=self.path.with_name('other.sqlite3')
        self.path.rename(other)
        self.path.symlink_to(other)
        self.assertFalse(self.use()['nonce_consumed'])

    def test_wrong_schema(self):
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE unexpected(x)')
        self.assertFalse(self.use()['nonce_consumed'])

    def test_invalid_signature_binding_not_consumed(self):
        self.expected['source']='4'*40
        self.assertFalse(self.use()['nonce_consumed'])
        self.expected['source']=self.payload['source']
        self.assertTrue(self.use()['nonce_consumed'])

    def test_expired(self):
        self.payload['expires_at']=self.payload['issued_at']
        self.assertFalse(self.use()['nonce_consumed'])
