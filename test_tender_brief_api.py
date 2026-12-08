import unittest
from datetime import date, timedelta
from test_business_routes import BusinessServer

class TenderBriefApiTests(unittest.TestCase):
    def test_opt_in_and_read_only(self):
        s=BusinessServer(self)
        path="/api/admin/tenders"
        token=s.session("COMMERCIAL")
        s.ok("POST",path,dict(title="QA",client="Fictif",reference="",deadline=(date.today()+timedelta(days=3)).isoformat(),
                              owner="",notes="",currency="GNF",budget="",stage="VEILLE"),session=token,status=201)
        forbidden=s.session("RH")
        before=s.fingerprint()
        self.assertNotIn("preparation_brief",s.ok("GET",path,session=token)["items"][0])
        brief=s.ok("GET",path+"?brief=1",session=token)["items"][0]["preparation_brief"]
        self.assertEqual(brief["attention"],"URGENT")
        self.assertEqual(brief["missing_fields"],["reference","owner","budget"])
        self.assertFalse(brief["submission_authorized"])
        self.assertEqual(s.call("GET",path+"?brief=2",session=token)[0],400)
        self.assertEqual(s.call("GET",path+"?brief=1",session=forbidden)[0],403)
        self.assertEqual(s.fingerprint(),before)
