#!/usr/bin/env python3
"""Read-only REC archive inventory; metadata is not proof of restoration."""
import argparse
import json
import stat
import time
from pathlib import Path

MAX_AGE = 26 * 3600

def inspect(directory, now=None):
    now = time.time() if now is None else now
    rows = []
    private = False
    try:
        info = directory.lstat()
        private = stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
        if private:
            for path in sorted(directory.glob("dsig-rec-*.dsigbak")):
                info = path.lstat()
                age = now - info.st_mtime
                valid = (stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
                         and info.st_size > 0 and age >= 0)
                rows.append({"archive": path.name, "bytes": info.st_size,
                             "age_seconds": round(age), "metadata_ok": valid})
    except OSError:
        private = False
    fresh = any(r["metadata_ok"] and r["age_seconds"] <= MAX_AGE for r in rows)
    return {"status": "PASS" if private and fresh and all(r["metadata_ok"] for r in rows) else "FAIL",
            "private_directory": private, "archives": rows, "fresh_archive": fresh,
            "restoration_verified": False, "production_authorized": False}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    report = inspect(args.directory)
    print(json.dumps(report))
    raise SystemExit(report["status"] != "PASS")
