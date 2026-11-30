import os
import unittest
from unittest.mock import patch
import test_rec_operational_consumption as fixtures
from rec_transaction_journal import digest
from rec_operational_authorize_contract import authorize
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import validate

class AuthorizationContractTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.OperationalConsumptionTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.e=self.f.envelope()
        self.report=dict(status='PASS',scope='caller_locked_operational_signature_review',
            transaction_id=self.f.expected['transaction_id'],journal_head=self.f.expected['journal_head'],
            bindings_sha256=digest(self.f.expected),operational_permit=False,production_authorized=False,
            activation_executed=False,nonce_consumed=False)
        self.root=self.f.path.parent
        self.lock=self.root/'global.lock'
        self.lock.touch(mode=0o600)
    def run_auth(self):
        with patch('rec_operational_authorize_contract.Registry'),patch('rec_operational_authorize_contract.Journal'),patch('rec_operational_authorize_contract.review_locked',return_value=self.report):
            r=authorize(registry=self.root,lock=self.lock,journal=self.root,
                operational_directory=self.root,operational_ledger=self.f.path,owner=os.getuid(),
                operational_envelope=self.e,operational_public=self.f.public,
                operational_pin=self.f.pin,rehearsal_pin='9'*64)
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['activation_executed'])
        return r
    def test_persist_once(self):
        self.assertEqual(self.run_auth()['status'],'PASS')
        self.assertEqual(self.run_auth()['status'],'BLOCKED')
        self.assertEqual(self.f.count(),1)
        with Storage(self.root,owner=os.getuid()) as s:
            self.assertEqual(validate(s.read()),'AUTHORIZED')
    def test_rejected_review(self):
        self.report['status']='BLOCKED'
        self.assertEqual(self.run_auth()['status'],'BLOCKED')
        self.assertEqual(self.f.count(),0)
    def test_interrupted_persistence(self):
        with patch('rec_operational_authorize_contract.Storage.advance',side_effect=OSError('injected')):
            r=self.run_auth()
        self.assertEqual(r['status'],'BLOCKED')
        self.assertTrue(r['manual_review_required'])
        self.assertEqual(self.f.count(),1)
        self.assertEqual(self.run_auth()['status'],'BLOCKED')
        with Storage(self.root,owner=os.getuid()) as s:
            self.assertEqual(validate(s.read()),'PREPARED')
