import hashlib
import json
import subprocess
import unittest

from rec_backup_source_provenance import capture
from rec_live_preflight import DOCKER


class SourceProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.manifest=dict(image_id='sha256:'+'b'*64,git_commit='c'*40)
        self.cid='a'*64
        self.started='synthetic-start'
        self.raw=b'encrypted-fixture'
        self.directory='/tmp/dsig-backup.ABC12345'
        self.archive=self.directory+'/archive.dsigbak'
        self.calls=[]
        self.restart=False
        self.bad_hash=False
        self.bad_report=False
        self.bad_cleanup=False
        self.bad_directory=False
        self.usage='--backup-encrypted --restore-isolated --verify-encrypted-backup'
        self.legacy_output='Restauration isolée vérifiée.\n'
        self.legacy_failure=False

    def invoke(self,args):
        self.calls.append(args)
        self.assertEqual(args[0],DOCKER)
        if args[1:3]==['container','inspect']:
            return json.dumps([dict(Id=self.cid,Image=self.manifest['image_id'],
                Config=dict(Labels={'org.opencontainers.image.revision':self.manifest['git_commit'],
                    'com.docker.compose.project':'dsig-rec','com.docker.compose.service':'dsig'}),
                State=dict(Status='running',Health=dict(Status='healthy'),StartedAt=self.started))]).encode()
        self.assertEqual(args[1:3],['exec',self.cid])
        cmd=args[3:]
        if cmd[0]=='mktemp':
            return (('/tmp/unrelated' if self.bad_directory else self.directory)+'\n').encode()
        if cmd[:3]==['python','server.py','--backup-encrypted']:
            if self.restart:self.started='restart'
        elif cmd==['python','server.py','--help']:
            return ('usage: server.py '+self.usage+'\n').encode()
        elif cmd[:3]==['python','server.py','--restore-isolated']:
            self.assertEqual(cmd[3:],[self.archive,self.directory+'/restored.sqlite3'])
            if self.legacy_failure:
                raise subprocess.CalledProcessError(1,args)
            return self.legacy_output.encode()
        elif cmd[:3]==['python','server.py','--verify-encrypted-backup']:
            return json.dumps(dict(status='FAIL' if self.bad_report else 'PASS',
                scope='isolated_backup_verification',temporary_directory_cleaned=True,
                plaintext_output_published=False,activation_executed=False,
                production_authorized=False,startup_authorized=False)).encode()
        elif cmd[0]=='sha256sum':
            h='0'*64 if self.bad_hash else hashlib.sha256(self.raw).hexdigest()
            return (h+'  '+self.archive+'\n').encode()
        elif cmd[:2]==['python','-c'] and len(cmd)==4:
            return self.raw
        elif cmd[0]=='rmdir' and self.bad_cleanup:
            raise OSError('cleanup failed')
        return b''

    def run_capture(self):
        return capture(self.manifest,invoke=self.invoke)

    def test_nominal(self):
        raw,report=self.run_capture()
        self.assertEqual(raw,self.raw)
        self.assertEqual(report['archive_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertTrue(report['cleanup_verified'])
        self.assertFalse(report['signed_attestation'])
        self.assertFalse(report['activation_executed'])

    def test_restart(self):
        self.restart=True
        with self.assertRaises(ValueError):self.run_capture()
        self.assertIn([DOCKER,'exec',self.cid,'rmdir','--',self.directory],self.calls)

    def test_wrong_hash(self):
        self.bad_hash=True
        with self.assertRaises(ValueError):self.run_capture()

    def test_bad_verification(self):
        self.bad_report=True
        with self.assertRaises(ValueError):self.run_capture()

    def test_cleanup_failure(self):
        self.bad_cleanup=True
        with self.assertRaises(OSError):self.run_capture()

    def test_unexpected_directory(self):
        self.bad_directory=True
        with self.assertRaises(ValueError):self.run_capture()
        self.assertFalse(any(c[3:4] in (['rm'],['rmdir']) for c in self.calls))

    def test_no_legacy_fallback(self):
        self.bad_report=True
        with self.assertRaises(ValueError):self.run_capture()
        self.assertFalse(any('--restore-isolated' in c for c in self.calls))

    def removed(self):
        return [DOCKER,'exec',self.cid,'rm','-f','--',self.archive,self.directory+'/restored.sqlite3'] in self.calls

    def test_legacy_source_without_verify_cli(self):
        # The active REC release a30df6c5 predates --verify-encrypted-backup.
        self.usage='--backup-encrypted --restore-isolated'
        raw,report=self.run_capture()
        self.assertEqual(raw,self.raw)
        self.assertTrue(report['restore_verified'])
        self.assertFalse(any('--verify-encrypted-backup' in c for c in self.calls))
        self.assertTrue(self.removed())
        self.assertEqual(self.calls[-2][3:],['rmdir','--',self.directory])

    def test_legacy_restore_failure(self):
        self.usage='--backup-encrypted --restore-isolated'
        self.legacy_failure=True
        with self.assertRaises(subprocess.CalledProcessError):self.run_capture()
        self.assertTrue(self.removed())

    def test_legacy_restore_unconfirmed(self):
        self.usage='--backup-encrypted --restore-isolated'
        self.legacy_output='\n'
        with self.assertRaises(ValueError):self.run_capture()
        self.assertTrue(self.removed())

    def test_unsupported_cli(self):
        self.usage='--backup-encrypted'
        with self.assertRaises(ValueError):self.run_capture()
        self.assertFalse(any(c[3:5]==['python','server.py'] and c[5:6] in (['--restore-isolated'],
                         ['--verify-encrypted-backup']) for c in self.calls))
        self.assertTrue(self.removed())

    def test_failed_probe_is_not_a_legacy_signal(self):
        self.usage=''
        with self.assertRaises(ValueError):self.run_capture()
        self.assertFalse(any('--restore-isolated' in c for c in self.calls))
