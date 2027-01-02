"""Offline assessment of a 72-hour observation record, without operational actions."""
from datetime import datetime, timedelta, timezone
import json
import re
import sys

FLAGS = ("health", "auth", "data_integrity", "backup", "resource_budget")
MAX_GAP = timedelta(hours=4)


def assess(report):
    if not isinstance(report, dict):
        return ["invalid report"]
    sha = report.get("candidate")
    if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{40}", sha):
        return ["invalid candidate"]
    if report.get("environment") not in ("isolated-rehearsal", "production"):
        return ["invalid environment"]
    records = report.get("records")
    if not isinstance(records, list) or not records:
        return ["no observations"]
    times = []
    errors = []
    for i, record in enumerate(records, 1):
        try:
            if not isinstance(record, dict):
                raise ValueError()
            value = record["timestamp"]
            if not isinstance(value, str) or not value.endswith("Z"):
                raise ValueError()
            ts = datetime.fromisoformat(value[:-1] + "+00:00").astimezone(timezone.utc)
        except (TypeError, ValueError, KeyError):
            return [f"record {i}: invalid UTC timestamp"]
        times.append(ts)
        if record.get("candidate") != sha:
            errors.append(f"record {i}: candidate changed")
        for flag in FLAGS:
            if record.get(flag) != "PASS":
                errors.append(f"record {i}: {flag} not PASS")
        if type(record.get("critical_incidents")) is not int or record["critical_incidents"] != 0:
            errors.append(f"record {i}: missing or nonzero critical incidents")
    if any(not timedelta(0) < b - a <= MAX_GAP for a, b in zip(times, times[1:])):
        errors.append("timestamps unordered, duplicate or gap above four hours")
    if times[-1] - times[0] < timedelta(hours=72):
        errors.append("less than 72 hours observed")
    if times[-1] > datetime.now(timezone.utc):
        errors.append("future evidence")
    return errors


def main():
    if len(sys.argv) != 2:
        print("usage: business_suite_observation.py REPORT.json", file=sys.stderr)
        return 2
    try:
        with open(sys.argv[1], encoding="utf-8") as file:
            errors = assess(json.load(file))
    except (OSError, ValueError):
        print("observation unreadable", file=sys.stderr)
        return 2
    print(json.dumps({"result": "INCOMPLETE" if errors else "OBSERVATION_RECORDED",
                      "production_authorized": False, "errors": errors}))
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
