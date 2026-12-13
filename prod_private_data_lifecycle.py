"""Classification of a dedicated data directory before initialization.
inspect() is read-only. settle_wal() is the only writer: it completes the SQLite
recovery left by an abrupt stop. No creation, migration or authorization here.
"""
import os
import stat
import sqlite3
from pathlib import Path
from contextlib import closing
import operations

def _identity(info):
    # Read-only SQLite inspection may update atime (including on relatime).
    # All identity, ownership, size and modification metadata remain pinned.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_uid, info.st_gid, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns)

DATABASE='requests.sqlite3'
SIDECARS=frozenset({DATABASE+'-wal',DATABASE+'-shm'})

def settle_wal(data_dir):
    """Fold a leftover write-ahead log into its database; True when one was found.

    The caller must hold the exclusive directory lock with every writer stopped.
    Without a log nothing is opened or written. Only a database already in WAL
    mode may own these files: a foreign, linked or unsafe one is refused untouched.
    """
    path=Path(data_dir)
    uid,gid=os.getuid(),os.getgid()
    found={p.name for p in path.iterdir()}
    if not found & SIDECARS:
        return False
    if DATABASE not in found or not found <= SIDECARS|{DATABASE}:
        raise ValueError('unexpected data files')
    for name in found:
        info=(path/name).lstat()
        if not uid or not gid or not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or (
                info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))!=(uid,gid,0o600):
            raise ValueError('unsafe data file')
    db=path/DATABASE
    with db.open('rb') as stream:
        header=stream.read(20)
    if header[:16]!=b'SQLite format 3\0' or header[18:20]!=b'\2\2':
        raise ValueError('write-ahead log without a WAL database')
    with closing(sqlite3.connect(db.absolute().as_uri()+'?mode=rw',uri=True,timeout=0)) as conn:
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA synchronous=FULL')
        busy,frames,moved=conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        if busy or frames!=moved:
            raise ValueError('write-ahead log still in use')
    # The last connection removes both files; their survival means another user.
    if {p.name for p in path.iterdir()}!={DATABASE}:
        raise ValueError('write-ahead log still present')
    return True

def inspect(data_dir):
    result=dict(status='FAIL',state='UNKNOWN',database_initialized=False,
                startup_authorized=False,production_authorized=False)
    try:
        path=Path(data_dir)
        uid,gid=os.getuid(),os.getgid()
        d=path.lstat()
        if not uid or not gid or not stat.S_ISDIR(d.st_mode) or (
                d.st_uid,d.st_gid,stat.S_IMODE(d.st_mode))!=(uid,gid,0o700):
            return result
        names={p.name for p in path.iterdir()}
        if not names:
            return dict(result,status='PASS',state='EMPTY')
        # Never guess whether journal recovery is safe, or create a missing DB.
        if names!={'requests.sqlite3'}:
            return result
        db=path/'requests.sqlite3'
        info=db.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or (
                info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))!=(uid,gid,0o600):
            return result
        # Immutable read avoids creating SQLite sidecars; only valid for a
        # quiescent directory under an independently enforced exclusive lock.
        with closing(sqlite3.connect(db.absolute().as_uri()+'?mode=ro&immutable=1',uri=True)) as conn:
            conn.execute('PRAGMA trusted_schema=OFF')
            tables={row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not operations.REQUIRED_TABLES<=tables:
                return result
            if conn.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
                return result
        if {p.name for p in path.iterdir()}!=names or _identity(db.lstat())!=_identity(info):
            return result
        return dict(result,status='PASS',state='EXISTING_SCHEMA')
    except (OSError,ValueError,TypeError,sqlite3.Error):
        return result
