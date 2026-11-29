import os
import tempfile
import unittest
from unittest.mock import patch

from rec_transaction_journal import Journal,digest
from rec_protected_inventory_journal import capture,persist,review,NAME
from rec_protected_docker_resources import REC_VOLUME


class ProtectedJournalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.j=Journal(self.temp.name,owner=os.getuid())
        self.j.__enter__()
        self.addCleanup(self.j.__exit__,None,None,None)
        self.source={'release_id':'a'*40}
        r=self.j.prepare('a'*40,'b'*40,'c'*64)
        r=self.j.advance(r['transaction_id'],r['head'],'BACKUP_VERIFIED','d'*64)
        self.record=self.j.advance(r['transaction_id'],r['head'],'AUTHORIZED','e'*64)
        self.cid='f'*64
        self.container=dict(schema_version=1,rec_id=self.cid,protected={'1'*64:{'status':'running'}})
        self.resource=dict(schema_version=1,rec_id=self.cid,volumes={REC_VOLUME:'2'*64},networks={'3'*64:'4'*64})
        for name,func in (
            ('generation',lambda *a:(self.cid,'start')),
            ('containers',lambda *a,**k:dict(status='PASS',snapshot=self.container)),
            ('resources',lambda *a,**k:dict(status='PASS',snapshot=self.resource))):
            p=patch('rec_protected_inventory_journal.'+name,side_effect=func)
            p.start()
            self.addCleanup(p.stop)

    def save(self):
        baseline=capture(self.record,self.source)
        return persist(self.j,self.record,baseline)

    def check(self,proof,**kwargs):
        return review(self.j,**(dict(expected_head=self.record['head'],
            expected_baseline_sha256=proof['baseline_sha256'],source=self.source)|kwargs))

    def test_nominal_no_transition(self):
        proof=self.save()
        self.assertEqual(self.check(proof)['status'],'PASS')
        self.assertEqual(self.j.read(),self.record)
        self.assertFalse(proof['operational_permit'])

    def test_no_overwrite(self):
        self.save()
        with self.assertRaises(FileExistsError):
            self.save()

    def test_changed_inventory(self):
        proof=self.save()
        self.resource['volumes'][REC_VOLUME]='5'*64
        self.assertEqual(self.check(proof)['status'],'BLOCKED')

    def test_changed_generation(self):
        proof=self.save()
        self.cid='6'*64
        self.assertEqual(self.check(proof)['status'],'BLOCKED')

    def test_wrong_digest_or_head(self):
        proof=self.save()
        self.assertEqual(self.check(proof,expected_baseline_sha256='0'*64)['status'],'BLOCKED')
        self.assertEqual(self.check(proof,expected_head='0'*64)['status'],'BLOCKED')

    def test_tampered_sidecar(self):
        proof=self.save()
        with open(os.path.join(self.temp.name,NAME),'wb') as stream:
            stream.write(b'{}')
        self.assertEqual(self.check(proof)['status'],'BLOCKED')

    def test_wrong_source(self):
        with self.assertRaises(ValueError):
            capture(self.record,{'release_id':'9'*40})
