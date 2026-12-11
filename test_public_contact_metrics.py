import sqlite3
import unittest
from public_contact_metrics import snapshot

class PublicContactMetricsTests(unittest.TestCase):
    def test_aggregate_only(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE contact_requests(status,language,erased_at,payload)")
        db.executemany("INSERT INTO contact_requests VALUES (?,?,?,?)",[("NOUVELLE","fr",None,"secret"),("NOUVELLE","fr",None,"secret2"),("NOUVELLE","en","erased","secret3")])
        before=db.total_changes
        result=snapshot(db)
        self.assertEqual(result["received_not_erased"],2)
        self.assertNotIn("secret",str(result))
        self.assertFalse(result["crm_transfer_verified"])
        self.assertEqual(db.total_changes,before)
