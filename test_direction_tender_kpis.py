import unittest
from datetime import date, timedelta
from test_business_routes import BusinessServer

class DirectionTenderKpiTests(unittest.TestCase):
    def test_open_deadlines_and_missing_owner(self):
        s=BusinessServer(self)
        path="/api/admin/tenders"
        today=date.today()
        for i,(days,stage,owner) in enumerate(((-1,"VEILLE",""),(7,"GO","QA"),(8,"PREPARATION",""),(-1,"PERDU",""))):
            s.ok("POST",path,dict(title="QA "+str(i),client="Fictif",reference="R"+str(i),
                deadline=(today+timedelta(days=days)).isoformat(),owner=owner,notes="",currency="GNF",budget="",stage=stage),status=201)
        director=s.session("DIRECTION")
        forbidden=s.session("COMMERCIAL")
        before=s.fingerprint()
        result=s.ok("GET","/api/admin/direction",session=director)
        self.assertEqual(result["strategic"]["tender_kpis"],{"overdue":1,"due_next_7_days":1,"missing_owner":2})
        self.assertEqual(s.fingerprint(),before)
        self.assertEqual(s.call("GET","/api/admin/direction",session=forbidden)[0],403)
