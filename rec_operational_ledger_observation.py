"""Read-only observation of a consumed operational signature.
A trusted local ledger is required; this is not a deployment permit.
"""
import hashlib
import os
import sqlite3
import stat
from contextlib import closing
from datetime import datetime,timezone
from prod_authorization import canonical,timestamp
from rec_operational_ledger import check_path,SCHEMA,VERSION
from rec_operational_approval import verify

def review(path,envelope,public_key,*,approved_pin,rehearsal_pin,expected):
    result=dict(status='BLOCKED',scope='operational_consumption_observation',
                operational_permit=False,activation_executed=False,production_authorized=False,
                nonce_consumed_again=False)
    try:
        path=check_path(path)
        before=path.lstat()
        if (not stat.S_ISREG(before.st_mode) or before.st_uid!=os.getuid()
            or stat.S_IMODE(before.st_mode)!=0o600 or before.st_nlink!=1):
            return result
        p=envelope['payload']
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA query_only=ON')
            db.execute('BEGIN')
            if (db.execute('PRAGMA user_version').fetchone()!=(VERSION,)
                or db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]
                or db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()!=[('table','rec_operational_consumed',SCHEMA)]):
                return result
            row=db.execute('SELECT payload_sha256,transaction_id,consumed_at FROM rec_operational_consumed WHERE nonce=?',(p['nonce'],)).fetchone()
            after=path.lstat()
            if ((before.st_dev,before.st_ino)!=(after.st_dev,after.st_ino) or row is None
                or row[:2]!=(hashlib.sha256(canonical(p)).hexdigest(),p['transaction_id'])):
                return result
            consumed_at=timestamp(row[2])
            if consumed_at>datetime.now(timezone.utc):
                return result
            if verify(envelope,public_key,approved_pin=approved_pin,rehearsal_pin=rehearsal_pin,
                      expected=expected,now=consumed_at)['status']!='PASS':
                return result
            result.update(status='PASS',transaction_id=p['transaction_id'],
                payload_sha256=row[0],consumed_at=row[2])
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,sqlite3.Error,RuntimeError):
        pass
    return result
