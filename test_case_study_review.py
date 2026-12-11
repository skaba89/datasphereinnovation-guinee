import unittest
from case_study_review import review
class CaseStudyTests(unittest.TestCase):
    def test_review_only(self):
        r=dict(title="Fictif",reviewer="QA",client_permission_sha256="a"*64,measurement_evidence_sha256="b"*64)
        self.assertFalse(review(r)["publication_authorized"])
        with self.assertRaises(ValueError):review(r|{"client_permission_sha256":""})
        with self.assertRaises(ValueError):review(r|{"publication_authorized":True})
