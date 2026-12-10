import unittest
from crm_emails import check_placeholders, DEFAULTS

class TemplateValidationTests(unittest.TestCase):
    def test_defaults_and_malformed(self):
        for _, _, _, subject, body in DEFAULTS:
            self.assertEqual(check_placeholders(subject),subject)
            self.assertEqual(check_placeholders(body),body)
        for text in ("{CONTACT}", "{{contact}}", "}{", "{contact1}", "{ contact }", "{contact}{unknown}"):
            with self.assertRaises(ValueError): check_placeholders(text)
