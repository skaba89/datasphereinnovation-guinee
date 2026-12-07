import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("size", Path(__file__).parent / "scripts/public-html-size-evidence.py")
size = importlib.util.module_from_spec(spec)
spec.loader.exec_module(size)

class PublicHtmlSizeTests(unittest.TestCase):
    def test_pass(self):
        report = size.inspect(lambda path: size.LIMIT)
        self.assertEqual(report["status"], "PASS")
        self.assertFalse(report["production_authorized"])

    def test_limits(self):
        for value in (0, -1, size.LIMIT + 1, True):
            with self.subTest(value=value):
                self.assertEqual(size.inspect(lambda path: value)["status"], "FAIL")

    def test_failed_request(self):
        def broken(path):
            raise OSError("private diagnostic")
        report = size.inspect(broken)
        self.assertEqual(report["status"], "FAIL")
        self.assertNotIn("private diagnostic", str(report))
