import copy
import unittest
from rec_isolated_docker_lifecycle import exact_result,CONSOLIDATED_RESULT

class ExactQualificationTests(unittest.TestCase):
    def test_strict_result_types_and_fields(self):
        expected=CONSOLIDATED_RESULT
        self.assertTrue(exact_result(copy.deepcopy(expected),expected))
        for key in ('business_checks','security_tests','synthetic_data_only','operational_permit'):
            with self.subTest(key=key):
                actual=copy.deepcopy(expected)
                actual[key]=str(actual[key])
                self.assertFalse(exact_result(actual,expected))
        actual=copy.deepcopy(expected)
        actual['checks']['extra']=True
        self.assertFalse(exact_result(actual,expected))
        actual=copy.deepcopy(expected)
        actual['checks']['business']=1
        self.assertFalse(exact_result(actual,expected))
