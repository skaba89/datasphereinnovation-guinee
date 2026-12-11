import unittest
from test_business_routes import BusinessServer

class RenewalFilterTests(unittest.TestCase):
    def test_reject_ambiguous_filters(self):
        s=BusinessServer(self)
        path="/api/admin/crm/saas-renewals"
        for query in ("?page=1&page=2","?risk=0","?unknown=1","?q="+"a"*121):
            self.assertEqual(s.call("GET",path+query,admin=True)[0],400)
        self.assertEqual(s.call("GET",path+"?q=&risk=",admin=True)[0],200)
