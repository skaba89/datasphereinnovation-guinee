import hashlib
import io
import json
import stat
import unittest
import warnings
import zipfile

from rec_ci_archive_verification import verify_archive,MAX_MEMBER
from rec_ci_qualification_evidence import bind,LIFECYCLE


class CIArchiveTests(unittest.TestCase):
    def setUp(self):
        self.commit='a'*40
        self.image='sha256:'+'b'*64
        self.report=json.dumps(dict(revision=self.commit,image_id=self.image,
            scope='github_hosted_synthetic_docker',existing_inventory_unchanged=True,
            fixture_journal=True,lifecycle=LIFECYCLE,production_authorized=False,
            activation_executed=False)).encode()
        self.envelope=bind(self.report,revision=self.commit,image=self.image,
            repository='skaba89/datasphereinnovation-guinee',run_id='123',attempt='1',
            event='push',ref='refs/heads/main')

    def archive(self,entries=None):
        stream=io.BytesIO()
        if entries is None:
            entries=[('report.json',self.report),('evidence.json',json.dumps(self.envelope).encode())]
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',UserWarning)
            with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED) as z:
                for name,value in entries:
                    z.writestr(name,value)
        return stream.getvalue()

    def check(self,raw,**kwargs):
        return verify_archive(raw,**(dict(expected_digest='sha256:'+hashlib.sha256(raw).hexdigest(),
            expected_size=len(raw),commit=self.commit,run_id=123,attempt=1)|kwargs))

    def test_valid_archive(self):
        result=self.check(self.archive())
        self.assertEqual(result['status'],'PASS')
        self.assertTrue(result['artifact_bytes_verified'])
        self.assertFalse(result['provenance_authenticated'])
        self.assertFalse(result['operational_permit'])

    def test_wrong_digest_or_size(self):
        raw=self.archive()
        self.assertEqual(self.check(raw,expected_digest='sha256:'+'0'*64)['status'],'BLOCKED')
        self.assertEqual(self.check(raw,expected_size=len(raw)+1)['status'],'BLOCKED')

    def test_duplicate_and_traversal(self):
        for name in ('report.json','../evidence.json','/evidence.json'):
            raw=self.archive([('report.json',self.report),(name,b'{}')])
            self.assertEqual(self.check(raw)['status'],'BLOCKED')

    def test_symlink(self):
        member=zipfile.ZipInfo('evidence.json')
        member.create_system=3
        member.external_attr=(stat.S_IFLNK|0o777)<<16
        raw=self.archive([('report.json',self.report),(member,b'/tmp/elsewhere')])
        self.assertEqual(self.check(raw)['status'],'BLOCKED')

    def test_oversized_uncompressed_member(self):
        raw=self.archive([('report.json',b'a'*(MAX_MEMBER+1)),('evidence.json',b'{}')])
        self.assertEqual(self.check(raw)['status'],'BLOCKED')

    def test_changed_envelope(self):
        self.envelope['report_sha256']='0'*64
        self.assertEqual(self.check(self.archive())['status'],'BLOCKED')

    def test_wrong_attempt_or_commit(self):
        raw=self.archive()
        self.assertEqual(self.check(raw,attempt=2)['status'],'BLOCKED')
        self.assertEqual(self.check(raw,commit='c'*40)['status'],'BLOCKED')

    def test_duplicate_json_and_invalid_zip(self):
        raw=self.archive([('report.json',self.report),('evidence.json',b'{"id":1,"id":2}')])
        self.assertEqual(self.check(raw)['status'],'BLOCKED')
        self.assertEqual(self.check(b'not a zip')['status'],'BLOCKED')
