import unittest
from test_business_routes import BusinessServer
import crm

class CatalogueFilterEvidenceTests(unittest.TestCase):
    def test_filter_and_access(self):
        s=BusinessServer(self)
        token=s.session("COMMERCIAL")
        path="/api/admin/crm/catalogue"
        self.assertEqual(s.ok("GET",path,session=token)["items"],crm.CATALOGUE)
        self.assertEqual([x["id"] for x in s.ok("GET",path+"?q=minefleet360",session=token)["items"]],["minefleet360"])
        self.assertEqual(s.ok("GET",path+"?q=unknown-product",session=token)["items"],[])
        self.assertEqual(s.call("GET",path+"?status=unknown",session=token)[0],400)
        self.assertEqual(s.call("GET",path+"?q=a&q=b",session=token)[0],400)
        self.assertEqual(s.call("GET",path,session=s.session("RH"))[0],403)
