import base64
import hashlib
import unittest
from datetime import datetime,timezone,timedelta
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from prod_authorization import canonical
from rec_business_evidence import CHECKS
from rec_signed_business_evidence import review
from rec_transaction_journal import digest

class SignedBusinessTests(unittest.TestCase):
    def test_valid_and_modified_report(self):
        key=Ed25519PrivateKey.generate()
        public=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
        now=datetime.now(timezone.utc)
        fmt=lambda x:x.strftime('%Y-%m-%dT%H:%M:%SZ')
        expected=dict(transaction_id='a'*32,release_id='b'*40,journal_head='c'*64,generation_sha256='d'*64)
        report=dict(**expected,environment='REC',production_authorized=False,checks=dict.fromkeys(CHECKS,True))
        expected['expected_sha256']=digest(report)
        payload=dict(purpose='DSIG-REC-BUSINESS-EVIDENCE-V1',issued_at=fmt(now-timedelta(seconds=5)),expires_at=fmt(now+timedelta(minutes=2)),report=report)
        envelope=dict(payload=payload,signature=base64.b64encode(key.sign(canonical(payload))).decode())
        args=dict(trusted_pin=hashlib.sha256(public).hexdigest(),operational_pin='1'*64,rehearsal_pin='2'*64,expected=expected)
        self.assertEqual(review(envelope,public,**args)['status'],'PASS')
        report['checks']['cms_read']=False
        self.assertEqual(review(envelope,public,**args)['status'],'BLOCKED')
