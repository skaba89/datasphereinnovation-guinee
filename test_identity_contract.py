import unittest
from identity_contract import capability_contract

class IdentityContractTests(unittest.TestCase):
    def test_mfa_and_client_scope(self):
        blocked=capability_contract("CLIENT",mfa_enabled=False)
        self.assertEqual(blocked["resources"],{})
        client=capability_contract("CLIENT",mfa_enabled=True)
        self.assertEqual(set(client["resources"]),{"client-portal"})
        for key in ("identity_verified","federation_enabled","token_issued","authorization_granted"):
            self.assertFalse(client[key])
        self.assertEqual(capability_contract("DIRECTION",mfa_enabled=True)["resources"]["direction"],["GET"])
        for role,mfa in (("UNKNOWN",True),("ADMIN",1),(None,False)):
            with self.assertRaises(ValueError):
                capability_contract(role,mfa_enabled=mfa)
