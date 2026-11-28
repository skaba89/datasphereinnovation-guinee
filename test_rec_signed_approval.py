import base64
import hashlib
import unittest
from datetime import datetime,timezone
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from prod_authorization import canonical
from rec_signed_approval import verify,PURPOSE


class RecApprovalTests(unittest.TestCase):
    def setUp(self):
        self.key=Ed25519PrivateKey.generate()
        self.public=self.key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        self.pin=hashlib.sha256(self.public).hexdigest()
        self.expected=dict(transaction_id='a'*32,source='b'*40,target='c'*40,
            image_id='sha256:'+'d'*64,config_sha256='e'*64,backup_sha256='f'*64,
            evidence_sha256='1'*64,journal_head='2'*64,nonce='3'*64)
        self.payload=dict(self.expected,schema=1,purpose=PURPOSE,environment='REC',
                          issued_at='2026-11-28T14:00:00Z',expires_at='2026-11-28T14:10:00Z')
        self.now=datetime(2026,11,28,14,5,tzinfo=timezone.utc)

    def envelope(self):
        return dict(payload=self.payload.copy(),signature=base64.b64encode(self.key.sign(canonical(self.payload))).decode())

    def check(self,status,envelope=None):
        result=verify(self.envelope() if envelope is None else envelope,self.public,
                      approved_pin=self.pin,expected=self.expected,now=self.now)
        self.assertEqual(result['status'],status)
        for key in ('nonce_consumed','activation_authorized','activation_executed','startup_authorized','production_authorized'):
            self.assertIs(result[key],False)

    def test_valid(self):
        self.check('PASS')

    def test_wrong_pin(self):
        self.pin='0'*64
        self.check('FAIL')

    def test_tampered_signature(self):
        envelope=self.envelope()
        envelope['signature']=base64.b64encode(bytes(64)).decode()
        self.check('FAIL',envelope)

    def test_each_binding(self):
        for key,value in self.expected.items():
            with self.subTest(key=key):
                self.payload[key]=value[:-1]+('0' if value[-1]!='0' else '1')
                self.check('FAIL')
                self.payload[key]=value

    def test_expired(self):
        self.now=datetime(2026,11,28,14,10,tzinfo=timezone.utc)
        self.check('FAIL')

    def test_future(self):
        self.now=datetime(2026,11,28,13,59,tzinfo=timezone.utc)
        self.check('FAIL')

    def test_excessive_validity(self):
        self.payload['expires_at']='2026-11-28T14:11:00Z'
        self.check('FAIL')

    def test_prod_scope(self):
        self.payload['environment']='PROD'
        self.check('FAIL')

    def test_wrong_purpose(self):
        self.payload['purpose']='DSIG-PROD-PRIVATE-RUNTIME-V2'
        self.check('FAIL')

    def test_unknown_field(self):
        self.payload['activation_authorized']=True
        self.check('FAIL')

    def test_missing_expected_binding(self):
        self.expected.pop('nonce')
        self.check('FAIL')
