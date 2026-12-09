import unittest
from rec_restart_contract import propose,review

class RestartContractTests(unittest.TestCase):
    def test_only_restart_changes(self):
        old={"name":"dsig-rec","services":{"dsig":{"environment":{"DSIG_ENV":"REC"}}}}
        new=propose(old)
        self.assertNotIn("restart",old["services"]["dsig"])
        self.assertEqual(new["services"]["dsig"]["restart"],"unless-stopped")
        self.assertFalse(review(old,new)["production_authorized"])
        new["services"]["dsig"]["privileged"]=True
        with self.assertRaises(ValueError): review(old,new)
