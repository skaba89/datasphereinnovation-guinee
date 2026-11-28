import copy
import json
import unittest
from rec_ci_readonly_client import retrieve,HOST,MAX_RESPONSE
import test_rec_ci_run_verification as fixtures


class FakeConnection:
    def __init__(self,owner):
        self.owner=owner
    def request(self,method,path,headers):
        self.owner.calls.append((method,path,headers))
    def getresponse(self):
        status,body=self.owner.responses.pop(0)
        class Response:
            def read(self,limit):
                return body[:limit]
        response=Response()
        response.status=status
        return response
    def close(self):
        self.owner.closed+=1


class ReadonlyClientTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.CIRunVerificationTests()
        f.setUp()
        self.f=f
        self.token='synthetic_token_'+'a'*30
        self.calls=[]
        self.closed=0
        self.responses=[(200,json.dumps(x).encode()) for x in (
            f.run,f.jobs,dict(total_count=1,artifacts=[f.artifact]),f.run)]

    def factory(self,host,port,**kwargs):
        self.assertEqual((host,port),(HOST,443))
        self.assertTrue(kwargs['context'].check_hostname)
        return FakeConnection(self)

    def check(self,**kwargs):
        return retrieve(self.token,**(dict(commit=self.f.commit,run_id=123,attempt=1,
                       connection_factory=self.factory)|kwargs))

    def test_fixed_readonly_paths(self):
        r=self.check()
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['metadata_authenticated'])
        self.assertFalse(r['provenance_authenticated'])
        self.assertFalse(r['operational_permit'])
        self.assertEqual(r['artifact_id'],45)
        self.assertEqual(self.closed,4)
        self.assertTrue(all(m=='GET' for m,_,_ in self.calls))
        self.assertEqual(self.calls[1][1],'/repos/skaba89/datasphereinnovation-guinee/actions/runs/123/attempts/1/jobs?per_page=100')
        self.assertNotIn(self.token,json.dumps(r))

    def test_redirect_refused(self):
        self.responses[0]=(302,b'')
        self.assertEqual(self.check()['status'],'BLOCKED')
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.closed,1)

    def test_oversized_response(self):
        self.responses[0]=(200,b'x'*(MAX_RESPONSE+1))
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_duplicate_json(self):
        self.responses[0]=(200,b'{"id":123,"id":456}')
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_ambiguous_artifact(self):
        self.responses[2]=(200,json.dumps(dict(total_count=2,artifacts=[self.f.artifact]*2)).encode())
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_changed_attempt(self):
        self.responses[3]=(200,json.dumps(self.f.run|{'run_attempt':2}).encode())
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_invalid_input_no_request(self):
        self.assertEqual(self.check(run_id=True)['status'],'BLOCKED')
        self.assertEqual(self.calls,[])
