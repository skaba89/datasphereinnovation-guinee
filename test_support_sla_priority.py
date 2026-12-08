import unittest
from datetime import date,timedelta
from test_business_routes import BusinessServer

class SupportSlaPriorityTests(unittest.TestCase):
    def test_priority_metrics_and_empty_denominator(self):
        s=BusinessServer(self)
        a=s.chain("sla-qa")
        path="/api/admin/crm/customer-success"
        ticket=s.ok("POST",path,dict(organization_id=a["organization"],title="QA critique",priority="CRITIQUE",due_on=date.today().isoformat()),status=201)["id"]
        s.ok("POST",path+"/"+ticket+"/resolve",dict(version=1,resolution="QA",csat=None,nps=None,feedback_note=""))
        token=s.session("DIRECTION")
        before=s.fingerprint()
        report=s.ok("GET","/api/admin/direction/customer-success",session=token)["sla_by_priority"]
        self.assertEqual(report["CRITIQUE"],dict(open=0,overdue=0,resolved=1,met=1,attainment_pct=100.0))
        self.assertIsNone(report["HAUTE"]["attainment_pct"])
        self.assertEqual(s.fingerprint(),before)
