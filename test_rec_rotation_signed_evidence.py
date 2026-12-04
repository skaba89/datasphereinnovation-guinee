import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from rec_rotation_signed_evidence import DOMAIN, verify_evidence
from rec_transaction_journal import canonical


class RotationSignatureTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        self.expected = dict(revision_id='a'*64, transaction_id='b'*32,
                             current_generation=1, runtime_generation=1,
                             archive_restore_sha256='c'*64, nonce='d'*64)
        self.payload = dict(self.expected, schema_version=1, environment='REC',
                            purpose='backup_key_rotation_rehearsal', issued_at=100, expires_at=200)

    def verify(self, payload=None, signature=None, **kw):
        payload = self.payload if payload is None else payload
        if signature is None:
            signature = self.key.sign(DOMAIN + canonical(payload))
        return verify_evidence(payload, signature, self.public,
                               **(dict(expected=self.expected, now=150) | kw))

    def test_valid_is_not_runtime_authority(self):
        result = self.verify()
        self.assertEqual(result['status'], 'PASS')
        self.assertFalse(result['operational_permit'])
        self.assertFalse(result['production_authorized'])

    def test_signature_tampering(self):
        signature = self.key.sign(DOMAIN + canonical(self.payload))
        self.assertEqual(self.verify(dict(self.payload, expires_at=201), signature)['status'], 'BLOCKED')
        self.assertEqual(self.verify(signature=b'x'*64)['status'], 'BLOCKED')

    def test_expired_future_and_excessive_ttl(self):
        for now in (99, 200, True):
            self.assertEqual(self.verify(now=now)['status'], 'BLOCKED')
        self.assertEqual(self.verify(dict(self.payload, expires_at=1001))['status'], 'BLOCKED')

    def test_purpose_and_binding(self):
        for key, value in [('environment','PROD'), ('purpose','promotion'),
                           ('revision_id','e'*64), ('transaction_id','f'*32),
                           ('runtime_generation',2), ('nonce','f'*64),
                           ('archive_restore_sha256','f'*64), ('schema_version',True)]:
            self.assertEqual(self.verify(dict(self.payload, **{key:value}))['status'], 'BLOCKED')
