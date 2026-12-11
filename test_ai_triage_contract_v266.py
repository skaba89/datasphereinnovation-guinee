import json
import unittest
from ai_request_triage import parse
from contact_form import NEEDS
from request_workflow import PRIORITIES

class AIContractTests(unittest.TestCase):
    def test_strict_json_and_schema(self):
        data=dict(categorie=sorted(NEEDS)[0],priorite=PRIORITIES[0],resume="Audit demandé.")
        raw=json.dumps(data)
        self.assertIsNotNone(parse(raw))
        for bad in ("prefix "+raw, raw+raw, raw[:-1]+',"resume":"autre"}',
                    json.dumps(data|{"extra":True}),json.dumps(data|{"categorie":[]}),
                    json.dumps(data|{"resume":"mot "*31})):
            self.assertIsNone(parse(bad))
