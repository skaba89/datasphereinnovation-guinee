import unittest
import hashlib
from rec_ci_artifact_download import download,download_verified,storage_target
import test_rec_ci_archive_verification as fixtures


class Connection:
    def __init__(self,owner):
        self.owner=owner
    def request(self,method,path,headers):
        self.owner.calls.append((method,path,headers))
    def getresponse(self):
        status,headers,body=self.owner.responses.pop(0)
        class Response:
            def getheaders(self):
                return headers
            def read(self,limit):
                return body[:limit]
        response=Response()
        response.status=status
        return response
    def close(self):
        self.owner.closed+=1


class ArtifactDownloadTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.CIArchiveTests()
        self.f.setUp()
        self.raw=self.f.archive()
        self.token='synthetic_token_'+'a'*30
        self.calls=[]
        self.hosts=[]
        self.closed=0
        self.location='https://artifact123.blob.core.windows.net/container/file?sig=synthetic'
        self.responses=[(302,[('Location',self.location)],b''),(200,[],self.raw)]

    def factory(self,host,port,**kwargs):
        self.hosts.append(host)
        self.assertEqual(port,443)
        self.assertTrue(kwargs['context'].check_hostname)
        return Connection(self)

    def get(self):
        return download(self.token,45,expected_size=len(self.raw),connection_factory=self.factory)

    def test_redirect_strips_token(self):
        self.assertEqual(self.get(),self.raw)
        self.assertEqual(self.hosts,['api.github.com','artifact123.blob.core.windows.net'])
        self.assertIn('Authorization',self.calls[0][2])
        self.assertNotIn('Authorization',self.calls[1][2])
        self.assertEqual(self.closed,2)

    def test_direct_response(self):
        self.responses=[(200,[],self.raw)]
        self.assertEqual(self.get(),self.raw)

    def test_bad_redirects(self):
        for url in ('http://artifact123.blob.core.windows.net/x?q=1',
            'https://evil.invalid/x?q=1','https://artifact123.blob.core.windows.net.evil.invalid/x?q=1',
            'https://user@artifact123.blob.core.windows.net/x?q=1',
            'https://artifact123.blob.core.windows.net:444/x?q=1'):
            with self.assertRaises(ValueError):
                storage_target(url)

    def test_second_redirect_refused(self):
        self.responses[1]=(302,[('Location',self.location)],b'')
        with self.assertRaisesRegex(ValueError,'^artifact download rejected$'):
            self.get()
        self.assertEqual(len(self.calls),2)

    def test_duplicate_location(self):
        self.responses[0][1].append(('location',self.location))
        with self.assertRaises(ValueError):
            self.get()
        self.assertEqual(len(self.calls),1)

    def test_size_mismatch(self):
        self.responses[1]=(200,[],self.raw+b'x')
        with self.assertRaises(ValueError):
            self.get()

    def test_verified_archive(self):
        result=download_verified(self.token,artifact_id=45,expected_size=len(self.raw),
            expected_digest='sha256:'+hashlib.sha256(self.raw).hexdigest(),
            commit=self.f.commit,run_id=123,attempt=1,connection_factory=self.factory)
        self.assertEqual(result['status'],'PASS')
        self.assertTrue(result['artifact_bytes_verified'])
        self.assertFalse(result['provenance_authenticated'])
