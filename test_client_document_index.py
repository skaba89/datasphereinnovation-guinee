import unittest
from test_business_routes import BusinessServer

class ClientDocumentIndexTests(unittest.TestCase):
    def test_contract_metadata_isolation(self):
        s=BusinessServer(self)
        a=s.chain("doc-a")
        b=s.chain("doc-b")
        token=s.session("CLIENT","client-a",organization=a["organization"])
        other=s.session("CLIENT","client-b",organization=b["organization"])
        before=s.fingerprint()
        path="/api/admin/client-portal?kind=documents"
        items=s.ok("GET",path,session=token)["items"]
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]["title"],"Doc doc-a")
        self.assertEqual(set(items[0]),{"title","size","created_at","reference","version"})
        self.assertEqual(s.ok("GET",path,session=other)["items"][0]["title"],"Doc doc-b")
        self.assertEqual(s.call("GET","/api/admin/documents/"+a["document"],session=token)[0],403)
        self.assertEqual(s.fingerprint(),before)
