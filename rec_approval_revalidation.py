"""Read-only revalidation of a consumed REC rehearsal approval.

Does not grant operational authorization. Caller must hold the global lock.
The trusted authority pin must be independently provisioned.
"""
import hashlib
import sqlite3
import stat
import os
from contextlib import closing

from datetime import datetime, timezone
from prod_authorization import canonical, timestamp
from rec_signed_approval import verify
from rec_approval_replay import check_path,SCHEMA,VERSION
from rec_transaction_journal import validate,digest
from rec_backup_receipt import validate as validate_receipt

FLAGS=dict(activation_authorized=False,activation_executed=False,
           startup_authorized=False,production_authorized=False)


def consumption_time(path,payload):
    path=check_path(path)
    before=path.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_uid!=os.getuid()
            or stat.S_IMODE(before.st_mode)!=0o600 or before.st_nlink!=1):
        return None
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        if (db.execute('PRAGMA user_version').fetchone()!=(VERSION,)
                or db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]
                or db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()!=[('table','rec_rehearsal_consumed',SCHEMA)]):
            return None
        row=db.execute('SELECT payload_sha256,transaction_id,consumed_at FROM rec_rehearsal_consumed WHERE nonce=?',
                       (payload['nonce'],)).fetchone()
        after=path.lstat()
        if ((before.st_dev,before.st_ino)!=(after.st_dev,after.st_ino) or row is None
                or row[:2]!=(hashlib.sha256(canonical(payload)).hexdigest(),payload['transaction_id'])):
            return None
        return timestamp(row[2])


def consumed(path,payload):
    return consumption_time(path,payload) is not None


def _review(record,receipt,envelope,public_key,*,approved_pin,ledger,target_manifest,source_manifest,
           expected_head,now=None,historical=False):
    checks=dict.fromkeys(('journal','receipt','envelope','signature','consumed'),False)
    try:
        checks['journal']=(validate(record)=='AUTHORIZED' and record['head']==expected_head
            and source_manifest['release_id']==record['source']
            and target_manifest['release_id']==record['target'])
        if not checks['journal']:
            raise ValueError('journal rejected')
        events=record['events']
        checks['receipt']=(digest(receipt)==events[1]['evidence_sha256']
            and validate_receipt(receipt,transaction_id=record['transaction_id'],
                source=record['source'],target=record['target'],image_id=source_manifest['image_id'],
                container_id=receipt['container_id'],started_at=receipt['started_at'],
                archive_sha256=receipt['archive_sha256'])['status']=='PASS')
        checks['envelope']=(hashlib.sha256(canonical(envelope)).hexdigest()==events[2]['evidence_sha256'])
        if not checks['receipt'] or not checks['envelope']:
            raise ValueError('evidence rejected')
        p=envelope['payload']
        expected=dict(transaction_id=record['transaction_id'],source=record['source'],target=record['target'],
            image_id=target_manifest['image_id'],config_sha256=target_manifest['configuration_sha256'],
            backup_sha256=receipt['archive_sha256'],evidence_sha256=events[0]['evidence_sha256'],
            journal_head=events[1]['hash'],nonce=p['nonce'])
        current=now if now is not None else datetime.now(timezone.utc)
        consumed_at=consumption_time(ledger,p)
        checks['consumed']=(consumed_at is not None and consumed_at<=current
            and timestamp(p['issued_at'])<=consumed_at<timestamp(p['expires_at']))
        if checks['consumed']:
            checks['signature']=verify(envelope,public_key,approved_pin=approved_pin,expected=expected,
                now=consumed_at if historical else current)['status']=='PASS'
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,sqlite3.Error,RuntimeError):
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',checks=checks,
                scope='historical_rehearsal_approval_review' if historical else 'consumed_rehearsal_approval_review',
                operational_permit=False,archive_bytes_verified=False,
                nonce_consumed_again=False,**FLAGS)


def review(record,receipt,envelope,public_key,*,approved_pin,ledger,target_manifest,source_manifest,
           expected_head,now=None):
    """Live review retains expiration enforcement."""
    return _review(record,receipt,envelope,public_key,approved_pin=approved_pin,ledger=ledger,
                   target_manifest=target_manifest,source_manifest=source_manifest,
                   expected_head=expected_head,now=now)


def review_historical(record,receipt,envelope,public_key,*,approved_pin,ledger,target_manifest,
                      source_manifest,expected_head,now=None):
    """Audit only: validate at the recorded consumption time, never grant a permit.

    Trusts the protected local ledger under the existing privileged-host boundary.
    Does not replace the live preactivation review or permit any transition.
    """
    return _review(record,receipt,envelope,public_key,approved_pin=approved_pin,ledger=ledger,
                   target_manifest=target_manifest,source_manifest=source_manifest,
                   expected_head=expected_head,now=now,historical=True)
