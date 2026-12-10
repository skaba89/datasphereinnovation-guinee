import unittest
from rec_incident_telegram import deliver,message

class IncidentTelegramTests(unittest.TestCase):
    def test_acceptance_and_retry(self):
        e=("a"*32,"OPEN",'["api_ready"]',100)
        calls=[]
        deliver(e,"token","chat",transport=lambda *a: calls.append(a) or True)
        self.assertIn("api_ready",calls[0][2])
        for receipt in (False,None,1):
            with self.assertRaises(ValueError):
                deliver(e,"token","chat",transport=lambda *a:receipt)
    def test_recovery_and_redaction(self):
        self.assertIn("RECOVERED",message(("a"*32,"RECOVERED","[]",200)))
        for raw in ('["secret"]','[]','["api_ready","api_ready"]'):
            with self.assertRaises(ValueError): message(("a"*32,"OPEN",raw,100))
