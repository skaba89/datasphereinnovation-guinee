"""Consume a separately signed REC operational approval exactly once.
Caller must derive independent expected bindings and hold the deployment lock.
No Docker or journal mutation; a consumed approval is not an activation permit.
"""
import hashlib
import json
import sqlite3
import stat
import os
from datetime import datetime,timezone
from contextlib import closing
from prod_authorization import canonical
from rec_operational_approval import verify
from rec_operational_ledger import check_path,SCHEMA,VERSION

def consume(path, envelope, public_key, *, approved_pin, rehearsal_pin, expected):
    checks = dict.fromkeys(('signature','ledger','single_use'),False)
    result = dict(status='FAIL',checks=checks,nonce_consumed=False,
                  scope='operational_consumption_only',operational_permit=False,activation_authorized=False,
                  activation_executed=False,startup_authorized=False,production_authorized=False)
    try:
        envelope = json.loads(canonical(envelope))
        expected = json.loads(canonical(expected))
        def valid():
            return verify(envelope,public_key,approved_pin=approved_pin,rehearsal_pin=rehearsal_pin,expected=expected)['status']=='PASS'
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
                if db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()!=[('table','rec_operational_consumed',SCHEMA)]:
                    return result
                current=path.lstat()
                if (current.st_dev,current.st_ino)!=(info.st_dev,info.st_ino):
                    return result
                checks['ledger']=True
                consumed_at=datetime.now(timezone.utc).replace(microsecond=0)
                if verify(envelope,public_key,approved_pin=approved_pin,rehearsal_pin=rehearsal_pin,
                          expected=expected,now=consumed_at)['status']!='PASS':
                    return result
                p=envelope['payload']
                db.execute('INSERT INTO rec_operational_consumed VALUES (?,?,?,?)',
                    (p['nonce'],hashlib.sha256(canonical(p)).hexdigest(),p['transaction_id'],
                     consumed_at.strftime('%Y-%m-%dT%H:%M:%SZ')))
            checks['single_use']=True
            result.update(status='PASS',nonce_consumed=True)
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,RuntimeError,AttributeError):
        pass
    return result
