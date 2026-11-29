import unittest
import os
from pathlib import Path
import test_rec_operational_consumption as fixtures
from rec_operational_journal_contract import prepare
from rec_operational_journal_storage import Storage
from rec_operational_ledger_observation import review as observe
from rec_operational_consumption_journal_audit import review
from rec_transaction_journal import digest

class ConsumptionJournalAuditTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.OperationalConsumptionTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.e=self.f.envelope()
        self.args=dict(approved_pin=self.f.pin,rehearsal_pin='9'*64,expected=self.f.expected)
        self.r=prepare(transaction_id=self.f.expected['transaction_id'],source=self.f.expected['source'],
            target=self.f.expected['target'],rehearsal_head=self.f.expected['journal_head'],
            evidence_sha256=digest(self.f.expected))
        self.storage=Storage(self.f.path.parent,owner=os.getuid())
        self.storage.__enter__()
        self.addCleanup(self.storage.__exit__,None,None,None)
        self.storage.create(self.r)
    def audit(self,record):
        r=review(self.storage,self.f.path,self.e,self.f.public,expected_head=record['head'],**self.args)
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['automatic_resume'])
        return r
    def test_interruption_after_consumption(self):
        self.assertEqual(self.f.call(self.e)['status'],'PASS')
        r=self.audit(self.r)
        self.assertEqual(r['status'],'BLOCKED')
        self.assertEqual(r['action'],'REVIEW_CONSUMED_BEFORE_JOURNAL')
        self.assertEqual(self.storage.read(),self.r)
        self.assertEqual(self.f.count(),1)
    def test_bound_consumption(self):
        self.assertEqual(self.f.call(self.e)['status'],'PASS')
        proof=observe(self.f.path,self.e,self.f.public,**self.args)
        updated=self.storage.advance(transaction_id=self.r['transaction_id'],expected_head=self.r['head'],
            state='AUTHORIZED',evidence_sha256=digest(proof))
        self.assertEqual(self.audit(updated)['status'],'PASS')
        self.assertEqual(self.audit(self.r)['status'],'BLOCKED')
        self.assertEqual(self.f.count(),1)
    def test_missing_consumption(self):
        self.assertEqual(self.audit(self.r)['status'],'BLOCKED')
        self.assertEqual(self.f.count(),0)
