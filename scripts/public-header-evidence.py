"""Read-only public HTTP header evidence. No deployment authorization."""
import json
from urllib.request import urlopen, Request

URL = "https://dsig-consulting.com/"
EXPECTED = {"x-content-type-options": "nosniff", "x-frame-options": "deny",
            "referrer-policy": "strict-origin-when-cross-origin",
            "cross-origin-opener-policy": "same-origin"}

def evaluate(headers):
    values = {k.lower(): v.strip().lower() for k, v in headers.items()}
    checks = {k: values.get(k) == v for k, v in EXPECTED.items()}
    csp = values.get("content-security-policy", "")
    directives = {part.strip() for part in csp.split(";")}
    checks["csp_object_none"] = "object-src 'none'" in directives
    checks["csp_frame_none"] = "frame-ancestors 'none'" in directives
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks, "production_authorized": False}

def inspect():
    try:
        with urlopen(Request(URL), timeout=10) as response:
            if response.geturl() != URL or response.status != 200:
                return {"status": "FAIL", "production_authorized": False}
            return evaluate(response.headers)
    except (OSError, ValueError):
        return {"status": "FAIL", "production_authorized": False}

if __name__ == "__main__":
    report = inspect()
    print(json.dumps(report))
    raise SystemExit(report["status"] != "PASS")
