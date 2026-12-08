import unittest
from test_business_routes import BusinessServer

class OrganizationCountryFilterTests(unittest.TestCase):
    def test_country_and_search_combined(self):
        s = BusinessServer(self)
        for name, country in (("Alpha GN","GN"),("Beta GN","GN"),("Alpha SN","SN")):
            s.ok("POST","/api/admin/crm/organizations",dict(name=name,kind="PROSPECT",country=country,notes=""),status=201)
        route="/api/admin/crm/organizations"
        actor=s.session("COMMERCIAL")
        result=s.ok("GET",route+"?country=gn&q=alpha",session=actor)
        self.assertEqual(result["total"],1)
        self.assertEqual([x["name"] for x in result["items"]],["Alpha GN"])
        self.assertEqual(s.ok("GET",route,session=actor)["total"],3)
        self.assertEqual(s.call("GET",route+"?country=GN&country=SN",session=actor)[0],400)
        self.assertEqual(s.call("GET",route+"?country=GN",session=s.session("RH"))[0],403)
