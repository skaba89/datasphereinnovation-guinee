import copy
import hashlib
import json
import unittest
from test_business_routes import BusinessServer
from kora_export import export_receivables, verify_export

def resign(report):
    report["sha256"]=hashlib.sha256(json.dumps({k:v for k,v in report.items() if k!="sha256"},sort_keys=True,separators=(",",":")).encode()).hexdigest()

class KoraVerificationTests(unittest.TestCase):
    def test_digest_and_semantic_integrity(self):
        s=BusinessServer(self)
        s.chain("kora-verify")
        with s.db() as db:
            report=export_receivables(db)
        result=verify_export(report)
        self.assertTrue(result["digest_valid"])
        self.assertFalse(result["import_authorized"])
        self.assertFalse(result["provenance_authenticated"])
        altered=copy.deepcopy(report)
        altered["items"][0]["reference"]="changed"
        with self.assertRaises(ValueError):verify_export(altered)
        for field,value in (("balance","399"),("amount","NaN"),("currency","ZZZ")):
            altered=copy.deepcopy(report)
            altered["items"][0][field]=value
            resign(altered)
            with self.assertRaises(ValueError):verify_export(altered)
        altered=copy.deepcopy(report)
        altered["items"].append(copy.deepcopy(altered["items"][0]))
        resign(altered)
        with self.assertRaises(ValueError):verify_export(altered)
