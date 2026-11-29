import unittest
from rec_operational_evidence_contract import review
from rec_operational_approval import PATTERNS

class EvidenceContractTests(unittest.TestCase):
    def setUp(self):
        self.b=dict(transaction_id='a'*32,source='b'*40,target='c'*40,image_id='sha256:'+'d'*64,
            config_sha256='e'*64,backup_sha256='f'*64,evidence_sha256='1'*64,journal_head='2'*64,nonce='3'*64,
            rehearsal_approval_sha256='4'*64,protected_inventory_sha256='5'*64,qualification_sha256='6'*64,
            source_container_id='7'*64,source_generation_sha256='8'*64)
    def test_nominal_not_permit(self):
        r=review(self.b,expected=self.b.copy())
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['evidence_independently_verified'])
    def test_every_binding(self):
        for k in PATTERNS:
            with self.subTest(key=k):
                changed=dict(self.b)
                changed[k]=changed[k][:-1]+'0'
                self.assertEqual(review(changed,expected=self.b)['status'],'BLOCKED')
    def test_missing_extra(self):
        for k in PATTERNS:
            changed=dict(self.b)
            del changed[k]
            self.assertEqual(review(changed,expected=changed)['status'],'BLOCKED')
        changed=dict(self.b,production_authorized=True)
        self.assertEqual(review(changed,expected=changed)['status'],'BLOCKED')
