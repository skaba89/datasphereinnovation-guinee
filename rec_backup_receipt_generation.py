"""Generate a rehearsal receipt from an actually verified private archive.

Source generation is supplied by the caller, not authenticated here.
The global deployment lock must be held by the caller. No live activation.
"""
import hashlib
import os
import stat
import tempfile
from pathlib import Path

from operations import MAX_ENCRYPTED_BYTES
from rec_restore_verification import verify_encrypted
from rec_transaction_journal import validate as validate_journal
from rec_backup_receipt import validate as validate_receipt


def read_archive(path,owner):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as handle:
        before=os.fstat(handle.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid!=owner
                or stat.S_IMODE(before.st_mode)!=0o600 or before.st_nlink!=1
                or not 0<before.st_size<=MAX_ENCRYPTED_BYTES):
            raise ValueError('unsafe archive')
        raw=handle.read(MAX_ENCRYPTED_BYTES+1)
        after=os.fstat(handle.fileno())
        if len(raw)!=before.st_size or fingerprint(before)!=fingerprint(after):
            raise ValueError('archive changed')
        return raw,fingerprint(after)


def fingerprint(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def generate(record,archive,*,active,served,image_id,container_id,started_at,owner=0):
    if validate_journal(record)!='PREPARED' or os.environ.get('DSIG_ENV')!='REC':
        raise ValueError('prepared REC rehearsal required')
    archive=Path(archive)
    resolved=archive.resolve(strict=True)
    if resolved==Path(active).resolve() or resolved.is_relative_to(Path(served).resolve()):
        raise ValueError('invalid archive source')
    raw,identity=read_archive(archive,owner)
    archive_hash=hashlib.sha256(raw).hexdigest()
    with tempfile.TemporaryDirectory(prefix='dsig-receipt-rec-') as directory:
        copy=Path(directory)/'archive.dsigbak'
        fd=os.open(copy,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as handle:
            handle.write(raw)
        report=verify_encrypted(copy,active=active,served=served)
        if (report['status']!='PASS' or report['temporary_directory_cleaned'] is not True
                or report['plaintext_output_published'] is not False):
            raise ValueError('verification rejected')
    current,current_identity=read_archive(archive,owner)
    if current_identity!=identity or hashlib.sha256(current).hexdigest()!=archive_hash:
        raise ValueError('archive changed during verification')
    receipt=dict(schema_version=1,environment='REC',transaction_id=record['transaction_id'],
        source=record['source'],target=record['target'],image_id=image_id,
        container_id=container_id,started_at=started_at,archive_sha256=archive_hash,
        encrypted=True,restore_verified=True,cleanup_verified=True,
        production_authorized=False,startup_authorized=False,activation_executed=False)
    if validate_receipt(receipt,transaction_id=record['transaction_id'],source=record['source'],
        target=record['target'],image_id=image_id,container_id=container_id,
        started_at=started_at,archive_sha256=archive_hash)['status']!='PASS':
        raise ValueError('receipt rejected')
    return dict(status='PASS',scope='rehearsal_receipt_generation',
                source_generation_authenticated=False,receipt=receipt,
                activation_authorized=False,activation_executed=False,
                production_authorized=False,startup_authorized=False)
