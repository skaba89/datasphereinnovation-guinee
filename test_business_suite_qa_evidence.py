import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("qa", Path(__file__).resolve().parent / "scripts/business_suite_qa_evidence.py")
qa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qa)
SHA = "a" * 40


def report():
    return {"commit": SHA, "jobs": [
        {"name": name, "conclusion": "success", "steps": [
            {"name": step, "conclusion": "success"} for step in steps]}
        for name, steps in qa.REQUIRED.items()]}


class EvidenceTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(qa.evaluate(report(), SHA), [])

    def test_wrong_commit(self):
        self.assertTrue(qa.evaluate(report(), "b" * 40))

    def test_missing_job(self):
        r = report()
        r["jobs"].pop()
        self.assertTrue(qa.evaluate(r, SHA))

    def test_skipped_step(self):
        r = report()
        r["jobs"][0]["steps"][0]["conclusion"] = "skipped"
        self.assertTrue(qa.evaluate(r, SHA))

    def test_duplicate_job(self):
        r = report()
        r["jobs"].append(r["jobs"][0])
        self.assertTrue(qa.evaluate(r, SHA))

    def test_invalid_input(self):
        self.assertTrue(qa.evaluate(None, SHA))


if __name__ == "__main__":
    unittest.main()
