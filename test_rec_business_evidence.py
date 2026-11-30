import unittest
from rec_business_evidence import CHECKS,review
from rec_transaction_journal import digest

class BusinessEvidenceTests(unittest.TestCase):
    def test_exact_document(self):
        args=dict(transaction_id='a'*32,release_id='b'*40,journal_head='c'*64,generation_sha256='d'*64)
        report=dict(**args,environment='REC',production_authorized=False,checks=dict.fromkeys(CHECKS,True))
        self.assertEqual(review(report,**args,expected_sha256=digest(report))['status'],'PASS')
        report['checks']['rbac_negative']=1
        self.assertEqual(review(report,**args,expected_sha256=digest(report))['status'],'BLOCKED')
        report['checks']['rbac_negative']=True
        self.assertEqual(review(report,**dict(args,release_id='e'*40),expected_sha256=digest(report))['status'],'BLOCKED')
