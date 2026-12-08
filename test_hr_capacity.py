import unittest
from test_business_routes import BusinessServer

class HRCapacityTests(unittest.TestCase):
    def test_capacity_by_role_and_filter(self):
        s=BusinessServer(self)
        path="/api/admin/consultants"
        for i,(role,state) in enumerate((("Data","DISPONIBLE"),("Data","EN_MISSION"),("Cloud","DISPONIBLE"))):
            s.ok("POST",path,dict(name="QA "+str(i),email=f"qa{i}@example.invalid",role=role,skills="SQL",location="",experience="",availability="",notes="",status=state),status=201)
        token=s.session("RH")
        forbidden=s.session("CLIENT")
        before=s.fingerprint()
        report=s.ok("GET",path,session=token)
        self.assertEqual(report["capacity_by_role"]["Data"]["DISPONIBLE"],1)
        self.assertEqual(report["capacity_by_role"]["Data"]["EN_MISSION"],1)
        self.assertEqual(s.ok("GET",path+"?status=DISPONIBLE",session=token)["capacity_by_role"]["Data"]["EN_MISSION"],0)
        self.assertEqual(s.call("GET",path,session=forbidden)[0],403)
        self.assertEqual(s.fingerprint(),before)
