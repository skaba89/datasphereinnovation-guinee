import unittest
from datetime import date,timedelta
from test_business_routes import BusinessServer

class CommercialDueActionsTests(unittest.TestCase):
    def test_mine_and_team_due_actions(self):
        s=BusinessServer(self)
        a=s.session("COMMERCIAL","qa-a")
        b=s.session("COMMERCIAL","qa-b")
        path="/api/admin/crm/tasks"
        for actor,kind,days in ((a,"APPEL",0),(a,"EMAIL",1),(b,"RELANCE",-1)):
            s.ok("POST",path,dict(title="QA",kind=kind,due_date=(date.today()+timedelta(days=days)).isoformat(),opportunity_id="",owner_id="me"),session=actor,status=201)
        before=s.fingerprint()
        mine=s.ok("GET",path+"?view=mine",session=a)["due_actions_by_kind"]
        team=s.ok("GET",path+"?view=team",session=a)["due_actions_by_kind"]
        self.assertEqual((mine["APPEL"],mine["EMAIL"],mine["RELANCE"]),(1,0,0))
        self.assertEqual(team["RELANCE"],1)
        self.assertEqual(s.fingerprint(),before)
