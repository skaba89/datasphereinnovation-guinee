import gzip
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from rec_image_archive_preload import verify


class PreloadTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.data=b'synthetic archive bytes'
        self.archive=gzip.compress(self.data)
        self.image='sha256:'+'b'*64
        self.ci=dict(status='PASS',scope='ci_evidence_chain_review',
            metadata_authenticated=True,artifact_bytes_verified=True,
            checks=dict(metadata=True,archive=True,stable_evidence=True),
            run_id=123,run_attempt=1,git_commit='a'*40,ci_image_id=self.image,
            report_sha256='c'*64)
        self.m=dict(schema_version=1,scope='ci_qualified_image_candidate',
            git_commit='a'*40,image_id=self.image,run_id='123',run_attempt='1',
            architecture='linux/amd64',archive_file='image.tar.gz',
            archive_size=len(self.archive),archive_sha256=hashlib.sha256(self.archive).hexdigest(),
            report_sha256='c'*64,uncompressed_size=len(self.data),
            workflow_success_verified=False,operational_permit=False,
            production_authorized=False,activation_executed=False)
        self.write('image.tar.gz',self.archive)
        self.save()

    def write(self,name,raw):
        path=self.root/name
        path.write_bytes(raw)
        path.chmod(0o600)

    def save(self):
        self.write('manifest.json',json.dumps(self.m).encode())

    def check(self):
        return verify(self.root,self.ci,owner=os.getuid())

    def test_nominal_integrity_not_load_permission(self):
        r=self.check()
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['image_loaded'])
        self.assertFalse(r['layer_content_verified'])
        self.assertFalse(r['operational_permit'])

    def test_wrong_ci_image(self):
        self.ci['ci_image_id']='sha256:'+'d'*64
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_wrong_attempt(self):
        self.ci['run_attempt']=2
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_changed_archive(self):
        self.write('image.tar.gz',self.archive[:-1]+bytes([self.archive[-1]^1]))
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_decompression_limit(self):
        self.m['uncompressed_size']=1
        self.save()
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_symlink(self):
        (self.root/'image.tar.gz').unlink()
        (self.root/'image.tar.gz').symlink_to('/dev/null')
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_insecure_permissions(self):
        (self.root/'image.tar.gz').chmod(0o644)
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_extra_member(self):
        self.write('unexpected',b'x')
        self.assertEqual(self.check()['status'],'BLOCKED')
