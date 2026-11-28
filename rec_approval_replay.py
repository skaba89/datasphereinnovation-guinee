"""Persistent single-use REC rehearsal approvals; no activation capability.

A privileged rollback of the ledger is outside the local trust boundary.
Initialization is explicit and never performed by consume().
"""
import hashlib
import json
import os
import sqlite3
import stat
from pathlib import Path
from datetime import datetime, timezone
from contextlib import closing

from prod_authorization import canonical
from prod_private_replay import private_parent
from rec_signed_approval import verify

SCHEMA = "CREATE TABLE rec_rehearsal_consumed(nonce TEXT PRIMARY KEY NOT NULL CHECK(length(nonce)=64), payload_sha256 TEXT NOT NULL UNIQUE CHECK(length(payload_sha256)=64), transaction_id TEXT NOT NULL UNIQUE CHECK(length(transaction_id)=32), consumed_at TEXT NOT NULL)"
VERSION = 1
FILENAME = 'rec-rehearsal-ledger.sqlite3'


def check_path(path):
    path = Path(path)
    if path.name != FILENAME or not path.is_absolute() or path.resolve() != path:
        raise ValueError('invalid REC ledger path')
    private_parent(path)
    return path


def initialize(path):
    path = check_path(path)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(path.as_uri()+'?mode=rw',uri=True)) as db:
        db.execute('PRAGMA synchronous=FULL')
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute(SCHEMA)
            db.execute('PRAGMA user_version=1')
    fd = os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def consume(path, envelope, public_key, *, approved_pin, expected):
    checks = dict.fromkeys(('signature','ledger','single_use'),False)
    result = dict(status='FAIL',checks=checks,nonce_consumed=False,
                  scope='rehearsal_only',activation_authorized=False,
                  activation_executed=False,startup_authorized=False,production_authorized=False)
    try:
        envelope = json.loads(canonical(envelope))
        expected = json.loads(canonical(expected))
        def valid():
            return verify(envelope,public_key,approved_pin=approved_pin,expected=expected)['status']=='PASS'
        if not valid():
            return result
        checks['signature']=True
        path=check_path(path)
        info=path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
                or stat.S_IMODE(info.st_mode)!=0o600 or info.st_nlink!=1):
            return result
        with closing(sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,timeout=10)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA synchronous=FULL')
            with db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute('PRAGMA user_version').fetchone()!=(VERSION,) or db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
                    return result
                if db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()!=[('table','rec_rehearsal_consumed',SCHEMA)]:
                    return result
                current=path.lstat()
                if (current.st_dev,current.st_ino)!=(info.st_dev,info.st_ino):
                    return result
                checks['ledger']=True
                if not valid():
                    return result
                p=envelope['payload']
                db.execute('INSERT INTO rec_rehearsal_consumed VALUES (?,?,?,?)',
                    (p['nonce'],hashlib.sha256(canonical(p)).hexdigest(),p['transaction_id'],
                     datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')))
            checks['single_use']=True
            result.update(status='PASS',nonce_consumed=True)
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,RuntimeError,AttributeError):
        pass
    return result
