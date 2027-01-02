from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("observation", Path(__file__).resolve().parent / "scripts/business_suite_observation.py")
obs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(obs)
SHA = "c" * 40


def report():
    start = datetime.now(timezone.utc) - timedelta(hours=74)
    return {"candidate": SHA, "environment": "isolated-rehearsal", "records": [
        {"timestamp": (start + timedelta(hours=i)).isoformat().replace("+00:00", "Z"),
         "candidate": SHA, "critical_incidents": 0, **{k: "PASS" for k in obs.FLAGS}}
        for i in range(0, 73, 4)]}


class ObservationTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(obs.assess(report()), [])

    def test_missing_interval(self):
        r = report()
        r["records"].pop(2)
        self.assertTrue(obs.assess(r))

    def test_short(self):
        r = report()
        r["records"].pop()
        self.assertTrue(obs.assess(r))

    def test_incident(self):
        r = report()
        r["records"][1]["critical_incidents"] = 1
        self.assertTrue(obs.assess(r))

    def test_candidate_changed(self):
        r = report()
        r["records"][3]["candidate"] = "d" * 40
        self.assertTrue(obs.assess(r))

    def test_unknown_health(self):
        r = report()
        r["records"][0]["health"] = "UNKNOWN"
        self.assertTrue(obs.assess(r))

    def test_future(self):
        r = report()
        r["records"][-1]["timestamp"] = "2999-01-01T00:00:00Z"
        self.assertTrue(obs.assess(r))


if __name__ == "__main__":
    unittest.main()
