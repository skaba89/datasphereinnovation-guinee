import unittest
from datetime import date,timedelta
from test_business_routes import BusinessServer

class FollowupTests(unittest.TestCase):
    def test_open_followups_only(self):
        s=BusinessServer(self)
        today=date.today()
        for i,(days,state) in enumerate(((-1,"QUALIFIE"),(0,"PROSPECT"),(7,"NEGOCIATION"),(8,"PROPOSITION"),(-2,"PERDU"))):
            s.ok("POST","/api/admin/crm",dict(company="QA "+str(i),contact="",email="",title="Test",mode="CONSEIL",skills="",consultant_id="",next_action="",followup=(today+timedelta(days=days)).isoformat(),notes="",status=state),status=201)
        token=s.session("DIRECTION")
        before=s.fingerprint()
        result=s.ok("GET","/api/admin/direction",session=token)
        self.assertEqual(result["strategic"]["commercial_kpis"],{"overdue_followups":1,"due_next_7_days":2})
        self.assertEqual(s.fingerprint(),before)
