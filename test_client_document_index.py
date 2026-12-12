import unittest
from test_business_routes import BusinessServer

class ClientDocumentIndexTests(unittest.TestCase):
    def test_contract_metadata_default_denied(self):
        s=BusinessServer(self)
        a=s.chain("doc-a")
        b=s.chain("doc-b")
        token=s.session("CLIENT","client-a",organization=a["organization"])
        other=s.session("CLIENT","client-b",organization=b["organization"])
        before=s.fingerprint()
        path="/api/admin/client-portal?kind=documents"
        for session in (token,other):
            result=s.ok("GET",path,session=session)
            self.assertEqual(result["items"],[])
            self.assertEqual(result["total"],0)
        self.assertEqual(s.call("GET","/api/admin/documents/"+a["document"],session=token)[0],403)
        self.assertEqual(s.fingerprint(),before)
