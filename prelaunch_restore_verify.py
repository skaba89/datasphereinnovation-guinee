"""Verify downloaded V240 Fernet archive in memory. No remote writes or live DB access."""
import hashlib
import hmac
import re
import sqlite3
from contextlib import closing
from cryptography.fernet import Fernet

def verify(blob, key, expected_sha, expected_tables):
    if (not isinstance(blob,bytes) or not 0<len(blob)<=128*1024*1024
        or not isinstance(expected_sha,str) or not re.fullmatch(r"[0-9a-f]{64}",expected_sha)
        or type(expected_tables) is not int or expected_tables<1):
        raise ValueError("invalid restore evidence")
    if not hmac.compare_digest(hashlib.sha256(blob).hexdigest(),expected_sha):
        raise ValueError("archive digest mismatch")
    raw=Fernet(key).decrypt(blob)
    if not raw.startswith(b"SQLite format 3\x00"):
        raise ValueError("not a SQLite archive")
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(raw)
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("database integrity failed")
        count=db.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        if count!=expected_tables:
            raise ValueError("unexpected table count")
    return {"status":"PASS","sha256":expected_sha,"table_count":count,"remote_provenance_verified":False,"business_backup_qualified":False,"production_authorized":False}
