import os
import hashlib
import gzip
import unittest
from rec_combined_archive_review import review
import test_rec_image_archive_preload as fixtures
import test_rec_docker_tar_policy as tar

class CombinedArchiveTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.PreloadTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root,self.m,self.ci=self.fixture.root,self.fixture.m,self.fixture.ci
        self.write,self.save=self.fixture.write,self.fixture.save
        f=tar.DockerTarPolicyTests()
        f.setUp()
        f.commit=self.m['git_commit']
        raw=f.archive()
        self.archive=gzip.compress(raw)
        self.m.update(image_id=f.image,archive_size=len(self.archive),
                      archive_sha256=hashlib.sha256(self.archive).hexdigest(),uncompressed_size=len(raw))
        self.ci['ci_image_id']=f.image
        self.write('image.tar.gz',self.archive)
        self.save()
    def combined(self,expected=None):
        return review(self.root,self.ci,expected_archive_sha256=expected or self.m['archive_sha256'],owner=os.getuid())
    def test_combined_pass(self):
        r=self.combined()
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['image_loaded'])
    def test_wrong_external_digest(self):
        self.assertEqual(self.combined('0'*64)['status'],'BLOCKED')
    def test_non_tar_even_with_valid_digest(self):
        raw=gzip.compress(b'not tar')
        self.write('image.tar.gz',raw)
        self.m.update(archive_size=len(raw),archive_sha256=hashlib.sha256(raw).hexdigest(),uncompressed_size=7)
        self.save()
        self.assertEqual(self.combined()['status'],'BLOCKED')
