"""Read-only integrity check of a standalone restored SQLite fixture.
Not a live database or backup authenticity check.
"""
import os
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

def review(path):
    result=dict(status='BLOCKED',scope='isolated_sqlite_integrity',operational_permit=False,
                production_authorized=False,live_data_integrity_verified=False)
    try:
        path=Path(path)
        if not path.is_absolute() or path.resolve()!=path:
            return result
        before=path.lstat()
        if (not stat.S_ISREG(before.st_mode) or before.st_uid!=os.getuid()
            or stat.S_IMODE(before.st_mode)!=0o600 or before.st_nlink!=1
            or before.st_size<100 or before.st_size>128*1024*1024):
            return result
        if any(Path(str(path)+suffix).exists() for suffix in ('-wal','-shm','-journal')):
            return result
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA query_only=ON')
            if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or db.execute('PRAGMA foreign_key_check').fetchone() is not None:
                return result
            count=db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\'").fetchone()[0]
        after=path.lstat()
        if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns) or count<1:
            return result
        result.update(status='PASS',table_count=count,sqlite_integrity=True,foreign_keys_verified=True)
    except (OSError,ValueError,TypeError,sqlite3.Error):
        pass
    return result
