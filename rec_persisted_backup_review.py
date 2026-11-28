"""Review durable REC rehearsal backup artifacts without mutation.

Caller holds the global deployment lock. Hash verification does not decrypt
the archive or independently authenticate the unsigned provenance report.
"""
import hashlib
import os
import stat

from operations import MAX_ENCRYPTED_BYTES
from rec_registry_reader import checked_dir,read_private,decode
from rec_transaction_journal import validate,digest
from rec_backup_receipt import validate as validate_receipt
from rec_promotion_evidence_binding import FLAGS
from rec_backup_receipt_generation import fingerprint


def archive_digest(fd,owner):
    child=os.open('archive.dsigbak',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    with os.fdopen(child,'rb') as handle:
        before=os.fstat(handle.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid!=owner
                or stat.S_IMODE(before.st_mode)!=0o600 or before.st_nlink!=1
                or not 0<before.st_size<=MAX_ENCRYPTED_BYTES):
            raise ValueError('unsafe archive')
        h=hashlib.sha256()
        length=0
        while True:
            chunk=handle.read(1024*1024)
            if not chunk:
                break
            length+=len(chunk)
            if length>MAX_ENCRYPTED_BYTES:
                raise ValueError('archive too large')
            h.update(chunk)
        after=os.fstat(handle.fileno())
        current=os.stat('archive.dsigbak',dir_fd=fd,follow_symlinks=False)
        if length!=before.st_size or fingerprint(before)!=fingerprint(after) or fingerprint(after)!=fingerprint(current):
            raise ValueError('archive changed')
        return h.hexdigest()


def review(record,backup_root,source_manifest,*,expected_head,owner=0):
    checks=dict.fromkeys(('journal','private_files','archive','receipt','provenance','stable'),False)
    try:
        checks['journal']=(validate(record) in ('BACKUP_VERIFIED','AUTHORIZED')
            and record['head']==expected_head and source_manifest['release_id']==record['source'])
        if not checks['journal']:
            raise ValueError('journal rejected')
        root=os.open(backup_root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            checked_dir(root,owner)
            name=record['transaction_id']
            fd=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=root)
            try:
                checked_dir(fd,owner)
                entries={'archive.dsigbak','receipt.json','provenance.json'}
                if set(os.listdir(fd))!=entries:
                    raise ValueError('unexpected artifact set')
                receipt_raw=read_private(fd,'receipt.json',owner)
                proof_raw=read_private(fd,'provenance.json',owner)
                receipt,proof=decode(receipt_raw),decode(proof_raw)
                actual=archive_digest(fd,owner)
                checks['private_files']=True
                checks['archive']=actual==receipt['archive_sha256']
                checks['receipt']=(digest(receipt)==record['events'][1]['evidence_sha256']
                    and validate_receipt(receipt,transaction_id=name,source=record['source'],
                        target=record['target'],image_id=source_manifest['image_id'],
                        container_id=receipt['container_id'],started_at=receipt['started_at'],
                        archive_sha256=actual)['status']=='PASS')
                expected=dict(status='PASS',scope='pinned_container_backup_capture',
                    container_id=receipt['container_id'],started_at=receipt['started_at'],
                    image_id=source_manifest['image_id'],archive_sha256=actual,
                    restore_verified=True,cleanup_verified=True,signed_attestation=False,
                    activation_executed=False,production_authorized=False,startup_authorized=False)
                checks['provenance']=(set(proof)==set(expected) and all(
                    proof[k] is v if type(v) is bool else proof[k]==v for k,v in expected.items()))
                current=os.stat(name,dir_fd=root,follow_symlinks=False)
                original=os.fstat(fd)
                checks['stable']=((current.st_dev,current.st_ino)==(original.st_dev,original.st_ino)
                    and set(os.listdir(fd))==entries
                    and read_private(fd,'receipt.json',owner)==receipt_raw
                    and read_private(fd,'provenance.json',owner)==proof_raw
                    and archive_digest(fd,owner)==actual)
            finally:
                os.close(fd)
        finally:
            os.close(root)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',checks=checks,
                scope='persisted_rehearsal_backup_review',
                archive_bytes_verified=checks['archive'] and checks['receipt'] and checks['stable'],
                independent_restore_verified=False,signed_attestation=False,
                **FLAGS)
