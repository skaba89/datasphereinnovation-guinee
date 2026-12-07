import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("monitor", Path(__file__).parent / "scripts/public-monitor-evidence.py")
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)

class MonitorEvidenceTests(unittest.TestCase):
    def test_pass(self):
        report = monitor.inspect(lambda path: dict(http_status=200, latency_ms=20, certificate_days=30))
        self.assertEqual(report["status"], "PASS")
        self.assertFalse(report["production_authorized"])
        self.assertEqual(len(report["checks"]), 3)

    def test_failures(self):
        for status, latency, days in [(302, 20, 30), (200, 3001, 30), (200, 20, 13)]:
            with self.subTest(status=status, latency=latency, days=days):
                self.assertEqual(monitor.inspect(lambda path: dict(http_status=status, latency_ms=latency, certificate_days=days))["status"], "FAIL")

    def test_network_failure(self):
        def broken(path):
            raise OSError("private diagnostic")
        report = monitor.inspect(broken)
        self.assertEqual(report["status"], "FAIL")
        self.assertNotIn("private diagnostic", str(report))
