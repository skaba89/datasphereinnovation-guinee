#!/usr/bin/env python3
"""Read-only public HTTPS latency/TLS observation; never authorizes deployment."""
import json
import ssl
import time
from datetime import datetime, timezone
from http.client import HTTPSConnection

HOST = "dsig-consulting.com"
PATHS = ("/", "/en.html", "/healthz")

def probe(path):
    start = time.monotonic()
    conn = HTTPSConnection(HOST, timeout=10, context=ssl.create_default_context())
    try:
        conn.connect()
        cert = conn.sock.getpeercert()
        expires = ssl.cert_time_to_seconds(cert["notAfter"])
        conn.request("GET", path)
        response = conn.getresponse()
        return {"path": path, "http_status": response.status,
                "latency_ms": round((time.monotonic()-start)*1000),
                "certificate_days": int((expires-time.time())//86400)}
    finally:
        conn.close()

def inspect(request=probe):
    checks = []
    for path in PATHS:
        try:
            row = request(path)
            ok = (row["http_status"] == 200 and 0 <= row["latency_ms"] <= 3000
                  and row["certificate_days"] >= 14)
            checks.append({"path": path, "http_status": row["http_status"],
                           "latency_ms": row["latency_ms"],
                           "certificate_days": row["certificate_days"],
                           "status": "PASS" if ok else "FAIL"})
        except (OSError, ValueError, KeyError, TypeError):
            checks.append({"path": path, "status": "FAIL"})
        except Exception:
            checks.append({"path": path, "status": "FAIL"})
    return {"utc": datetime.now(timezone.utc).isoformat(),
            "status": "PASS" if all(x["status"] == "PASS" for x in checks) else "FAIL",
            "checks": checks, "production_authorized": False}

if __name__ == "__main__":
    report = inspect()
    print(json.dumps(report))
    raise SystemExit(report["status"] != "PASS")
