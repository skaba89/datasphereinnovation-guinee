import unittest
from test_business_routes import BusinessServer

class RegionalSummaryTests(unittest.TestCase):
    def test_summary_before_pagination(self):
        s=BusinessServer(self)
        path="/api/admin/crm/organizations"
        for name,kind,country in (("Alpha","CLIENT","GN"),("Beta","PROSPECT","gn"),("Gamma","PARTENAIRE","SN")):
            s.ok("POST",path,dict(name=name,kind=kind,country=country,notes=""),status=201)
        token=s.session("COMMERCIAL")
        before=s.fingerprint()
        report=s.ok("GET",path,session=token)
        self.assertEqual(report["country_summary"],{"gn":{"CLIENT":1,"PROSPECT":1,"PARTENAIRE":0},"sn":{"CLIENT":0,"PROSPECT":0,"PARTENAIRE":1}})
        self.assertEqual(s.ok("GET",path+"?country=GN",session=token)["country_summary"],{"gn":report["country_summary"]["gn"]})
        self.assertEqual(s.fingerprint(),before)
