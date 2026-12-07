"""Bounded public HTML transfer observation, not a Core Web Vitals benchmark."""
import json
from urllib.request import Request, urlopen

ORIGIN = "https://dsig-consulting.com"
PATHS = ("/", "/en.html")
LIMIT = 512 * 1024

def measure(path):
    url = ORIGIN + path
    with urlopen(Request(url, headers={"Accept-Encoding": "identity"}), timeout=10) as response:
        if response.geturl() != url or response.status != 200 or response.headers.get_content_type() != "text/html":
            raise ValueError("unexpected response")
        if response.headers.get("Content-Encoding", "identity").lower() != "identity":
            raise ValueError("unexpected encoding")
        return len(response.read(LIMIT + 1))

def inspect(reader=measure):
    checks = []
    for path in PATHS:
        try:
            size = reader(path)
            ok = type(size) is int and 0 < size <= LIMIT
            checks.append({"path": path, "bytes": size, "pass": ok})
        except (OSError, ValueError, TypeError):
            checks.append({"path": path, "bytes": None, "pass": False})
    return {"status": "PASS" if all(row["pass"] for row in checks) else "FAIL",
            "checks": checks, "limit_bytes": LIMIT, "production_authorized": False}

if __name__ == "__main__":
    report = inspect()
    print(json.dumps(report))
    raise SystemExit(report["status"] != "PASS")
