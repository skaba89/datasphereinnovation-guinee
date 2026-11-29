"""Explicit provisioning of a separate operational ledger; no consumption or permit."""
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

SCHEMA = "CREATE TABLE rec_operational_consumed(nonce TEXT PRIMARY KEY NOT NULL CHECK(length(nonce)=64), payload_sha256 TEXT NOT NULL UNIQUE CHECK(length(payload_sha256)=64), transaction_id TEXT NOT NULL UNIQUE CHECK(length(transaction_id)=32), consumed_at TEXT NOT NULL)"
VERSION = 1
FILENAME = 'rec-operational-ledger.sqlite3'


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

