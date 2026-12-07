"""Verify independent commercial intake for regional clients over real HTTP."""
import unittest
from test_business_routes import BusinessServer

class RegionalLeadEvidenceTests(unittest.TestCase):
    def test_distinct_regional_requests_and_duplicate(self):
        s = BusinessServer(self)
        base = dict(nom="Contact fictif", besoin="Mission en régie", solution="",
                    message="Demande fictive", consent=True, website="")
        requests = []
        for org, email in (("Conakry QA", "gn@example.invalid"),
                           ("Dakar QA", "sn@example.invalid"),
                           ("Abidjan QA", "ci@example.invalid"),
                           ("Conakry QA", "gn@example.invalid")):
            requests.append(s.ok("POST", "/api/requests",
                                 dict(base, org=org, email=email), status=201)["id"])
        self.assertEqual(len(set(requests)), 4)
        with s.db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM opportunities").fetchone()[0], 3)
            self.assertEqual(dict(db.execute("SELECT outcome,count(*) FROM request_leads GROUP BY outcome")),
                             {"CREATED": 3, "DUPLICATE": 1})
