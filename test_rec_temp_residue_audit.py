import os
import tempfile
import time
import unittest
from pathlib import Path

from rec_temp_residue_audit import audit


class TempResidueAuditTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.now=int(time.time())+7200

    def run_audit(self,now=None):
        report=audit(self.root,owner=os.getuid(),now=self.now if now is None else now)
        self.assertFalse(report['cleanup_authorized'])
        self.assertFalse(report['cleanup_executed'])
        return report

    def directory(self,name='dsig-verify-rec-abcdefgh'):
        path=self.root/name
        path.mkdir(mode=0o700)
        return path

    def test_empty(self):
        self.assertEqual(self.run_audit()['status'],'PASS')

    def test_private_restore_preserved(self):
        path=self.directory()/'verified.sqlite3'
        path.write_bytes(b'synthetic')
        path.chmod(0o600)
        report=self.run_audit()
        self.assertEqual(report['status'],'REVIEW_REQUIRED')
        self.assertEqual(len(report['candidates']),1)
        self.assertEqual(path.read_bytes(),b'synthetic')

    def test_recent_ignored(self):
        self.directory()
        self.assertEqual(self.run_audit(int(time.time()))['candidates'],[])

    def test_unrelated_archive_preserved(self):
        path=self.root/'dsig-rec-20261128.dsigbak'
        path.write_bytes(b'keep')
        self.assertEqual(self.run_audit()['status'],'PASS')
        self.assertEqual(path.read_bytes(),b'keep')

    def test_partial(self):
        path=self.root/'.partial.ABC12345'
        path.touch(mode=0o600)
        report=self.run_audit()
        self.assertEqual(report['candidates'][0]['kind'],'encrypted_partial')
        self.assertTrue(path.exists())

    def test_symlink_not_followed(self):
        target=self.root/'unrelated'
        target.mkdir()
        (self.root/'dsig-restore-abcdefgh').symlink_to(target)
        report=self.run_audit()
        self.assertEqual(report['suspicious_count'],1)
        self.assertEqual(report['candidates'],[])

    def test_unexpected_content(self):
        path=self.directory()
        (path/'unrelated').write_text('keep')
        report=self.run_audit()
        self.assertEqual(report['suspicious_count'],1)
        self.assertEqual(report['candidates'],[])
        self.assertTrue((path/'unrelated').exists())

    def test_hardlink_refused(self):
        original=self.root/'original'
        original.touch(mode=0o600)
        os.link(original,self.root/'.partial.ABC12345')
        self.assertEqual(self.run_audit()['suspicious_count'],1)

    def test_root_symlink_refused(self):
        target=self.root/'target'
        target.mkdir()
        link=self.root/'link'
        link.symlink_to(target)
        report=audit(link,owner=os.getuid(),now=self.now)
        self.assertEqual(report['status'],'FAIL')
