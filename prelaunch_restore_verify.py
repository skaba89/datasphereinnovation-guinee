"""Verify downloaded V240 Fernet archive in an isolated temporary database. No remote writes or live DB access."""
import hashlib
import hmac
import re
import sqlite3
import os
import tempfile
from pathlib import Path
from contextlib import closing
from cryptography.fernet import Fernet

def verify(blob, key, expected_sha, expected_tables, *, scratch_dir=None):
    if (not isinstance(blob,bytes) or not 0<len(blob)<=128*1024*1024
        or not isinstance(expected_sha,str) or not re.fullmatch(r"[0-9a-f]{64}",expected_sha)
        or type(expected_tables) is not int or expected_tables<1):
        raise ValueError("invalid restore evidence")
    if not hmac.compare_digest(hashlib.sha256(blob).hexdigest(),expected_sha):
        raise ValueError("archive digest mismatch")
    raw=Fernet(key).decrypt(blob)
    if not raw.startswith(b"SQLite format 3\x00"):
        raise ValueError("not a SQLite archive")
    # Python 3.10 does not expose sqlite3.Connection.deserialize.
    # The private directory and file are removed on exit, even on failure.
    # Operators can supply a private RAM-backed scratch directory.
    if scratch_dir is not None:
        import stat
        scratch_dir=Path(scratch_dir)
        info=scratch_dir.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid()
                or stat.S_IMODE(info.st_mode)!=0o700):
            raise ValueError("private scratch directory required")
    with tempfile.TemporaryDirectory(prefix="dsig-restore-",dir=scratch_dir) as directory:
        path=Path(directory)/"restore.sqlite3"
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw)
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            if db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ValueError("database integrity failed")
            count=db.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            if count!=expected_tables:
                raise ValueError("unexpected table count")
    return {"status":"PASS","sha256":expected_sha,"table_count":count,"remote_provenance_verified":False,"business_backup_qualified":False,"production_authorized":False}
