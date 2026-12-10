import unittest
from rec_worker_readiness import evaluate

class ReadinessTests(unittest.TestCase):
    def test_worker_gate(self):
        cid="a"*64
        image="sha256:"+"b"*64
        c=dict(Id=cid,Image=image,Name="/dsig-rec-dsig-1",
            Config=dict(Labels={"com.docker.compose.project":"dsig-rec","com.docker.compose.service":"dsig"},Env=["DSIG_ENV=REC"]),
            State=dict(Running=True,Status="running",OOMKilled=False,Health={"Status":"healthy"}))
        self.assertEqual(evaluate(c,cid,image,True)["status"],"READY")
        self.assertFalse(evaluate(c,cid,image,True)["worker_execution_authorized"])
        self.assertEqual(evaluate(c,cid,image,1)["status"],"DEFERRED")
        c["State"]["Health"]["Status"]="starting"
        self.assertEqual(evaluate(c,cid,image,True)["status"],"DEFERRED")
        c["Config"]["Env"]=["DSIG_ENV=PROD"]
        with self.assertRaises(ValueError): evaluate(c,cid,image,True)
