import base64
import hashlib
import tempfile
import unittest
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from datetime import datetime,timezone,timedelta
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from prod_authorization import canonical
from rec_operational_approval import PURPOSE
from rec_operational_ledger import FILENAME,initialize
from rec_operational_consumption import consume

class OperationalConsumptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name).resolve()/FILENAME
        initialize(self.path)
        self.key=Ed25519PrivateKey.generate()
        self.public=self.key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        self.pin=hashlib.sha256(self.public).hexdigest()
        self.expected=dict(transaction_id='a'*32,source='b'*40,target='c'*40,image_id='sha256:'+'d'*64,
            config_sha256='e'*64,backup_sha256='f'*64,evidence_sha256='1'*64,journal_head='2'*64,nonce='3'*64,
            rehearsal_approval_sha256='4'*64,protected_inventory_sha256='5'*64,qualification_sha256='6'*64,
            source_container_id='7'*64,source_generation_sha256='8'*64)
    def envelope(self,**changes):
        now=datetime.now(timezone.utc)
        p=dict(self.expected,schema=1,purpose=PURPOSE,environment='REC',
            issued_at=(now-timedelta(seconds=5)).strftime('%Y-%m-%dT%H:%M:%SZ'),
            expires_at=(now+timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M:%SZ'))
        p.update(changes)
        return dict(payload=p,signature=base64.b64encode(self.key.sign(canonical(p))).decode())
    def call(self,e,**kw):
        args=dict(approved_pin=self.pin,rehearsal_pin='9'*64,expected=self.expected)
        args.update(kw)
        r=consume(self.path,e,self.public,**args)
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['activation_authorized'])
        return r
    def count(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute('SELECT count(*) FROM rec_operational_consumed').fetchone()[0]
    def test_replay(self):
        e=self.envelope()
        self.assertEqual(self.call(e)['status'],'PASS')
        self.assertEqual(self.call(e)['status'],'FAIL')
        self.assertEqual(self.count(),1)
    def test_concurrent(self):
        e=self.envelope()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(self.call,[e,e]))
        self.assertEqual(sorted(r['status'] for r in results),['FAIL','PASS'])
        self.assertEqual(self.count(),1)
    def test_invalid(self):
        for e in (self.envelope(purpose='DSIG-REC-PROMOTION-REHEARSAL-V1'),
                  self.envelope(expires_at='2000-01-01T00:00:00Z'),
                  self.envelope(backup_sha256='0'*64)):
            self.assertEqual(self.call(e)['status'],'FAIL')
        self.assertEqual(self.count(),0)
    def test_missing_ledger_not_initialized(self):
        self.path.unlink()
        self.assertEqual(self.call(self.envelope())['status'],'FAIL')
        self.assertFalse(self.path.exists())
