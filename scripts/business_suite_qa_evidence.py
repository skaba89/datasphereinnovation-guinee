"""Offline check of normalized CI evidence; never a release authorization."""
import json
import re
import sys

REQUIRED = {
    "real-docker-transaction": ("Run every transaction scenario on a private Docker daemon",),
    "candidate-business": ("Measure business acceptance inside the isolated candidate",),
    "qualification": ("cms-auth-http", "cms-mfa-composed", "cms-real-tls", "cms-operational-journey"),
    "pip-audit (3.10)": ("Audit pinned requirements",),
    "pip-audit (3.12)": ("Audit pinned requirements",),
    "docker-smoke": ("Validate disabled PROD review topology", "Verify isolated candidate regression suite",
                     "Verify Docker backup source and restored synthetic record"),
    "browser-acceptance": ("Browser acceptance tests", "V365 contact page to the CRM, real contact service and import, throwaway data"),
    "regression (3.10)": ("Python regression tests",),
    "regression (3.12)": ("Python regression tests", "Public media processing tests", "Public SEO export"),
    "public-docker-smoke": ("Test isolated PROD contact service image",),
}


def evaluate(report, expected_commit):
    errors = []
    if not isinstance(expected_commit, str) or not re.fullmatch(r"[a-f0-9]{40}", expected_commit):
        return ["invalid expected commit"]
    if not isinstance(report, dict) or report.get("commit") != expected_commit:
        return ["candidate commit missing or mismatched"]
    jobs = report.get("jobs")
    if not isinstance(jobs, list) or not all(isinstance(j, dict) for j in jobs):
        return ["invalid jobs"]
    for name, required in REQUIRED.items():
        matches = [j for j in jobs if j.get("name") == name]
        if len(matches) != 1:
            errors.append(f"{name}: missing or duplicate")
            continue
        job = matches[0]
        if job.get("conclusion") != "success":
            errors.append(f"{name}: not successful")
        steps = job.get("steps")
        if not isinstance(steps, list) or not all(isinstance(s, dict) for s in steps):
            errors.append(f"{name}: invalid steps")
            continue
        for step in required:
            found = [s for s in steps if s.get("name") == step]
            if len(found) != 1 or found[0].get("conclusion") != "success":
                errors.append(f"{name}: missing, duplicate or non-success step: {step}")
    return errors


def main():
    if len(sys.argv) != 3:
        print("usage: business_suite_qa_evidence.py REPORT.json EXPECTED_COMMIT", file=sys.stderr)
        return 2
    try:
        with open(sys.argv[1], encoding="utf-8") as file:
            errors = evaluate(json.load(file), sys.argv[2])
    except (OSError, ValueError):
        print("QA evidence unreadable", file=sys.stderr)
        return 2
    print(json.dumps({"result": "INCOMPLETE" if errors else "CI_EVIDENCE_PRESENT",
                      "production_authorized": False, "errors": errors}))
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
