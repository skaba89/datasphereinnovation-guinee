import unittest
from unittest.mock import patch
from candidate_network_guard import evaluate

class NetworkGuardTests(unittest.TestCase):
    @patch("candidate_network_guard.validate",return_value={"startup_authorized":False,"production_authorized":False})
    def test_network_identity(self,validate):
        name="dsig-prod-candidate_default"
        ident="a"*64
        c={"NetworkSettings":{"Networks":{name:{"NetworkID":ident}}}}
        n=dict(Id=ident,Name=name,Driver="bridge",Scope="local",Labels={"com.docker.compose.project":"dsig-prod-candidate"})
        self.assertTrue(evaluate(c,"image",n)["network_identity_verified"])
        self.assertFalse(evaluate(c,"image",n)["external_route_verified"])
        c["NetworkSettings"]["Networks"]["edge"]={}
        with self.assertRaises(ValueError): evaluate(c,"image",n)
