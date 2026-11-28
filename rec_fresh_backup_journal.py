"""Persist a fresh pinned-container backup before advancing a rehearsal journal.

A crash can leave an archive/receipt without a journal transition. Preserve
these files for manual review; never overwrite or automatically resume.
"""
import hashlib
import os
import subprocess
from pathlib import Path

from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry,checked_dir,read_private
from rec_transaction_journal import Journal,validate,digest,canonical
from rec_promotion_evidence_binding import revalidate,FLAGS
from rec_backup_source_provenance import capture
from rec_backup_journal_gate import generation
from rec_live_preflight import preflight,command,CANONICAL
from rec_backup_receipt import validate as validate_receipt


def persist(fd,name,raw):
    file=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
    with os.fdopen(file,'wb') as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    os.fsync(fd)


def bind(*,registry,lock,journal,backup_root,transaction_id,expected_head,
         qualification,ci,image,canonical_path=Path(CANONICAL),owner=0,invoke=command):
    try:
        with exclusive_lock(lock,owner), Registry(registry,owner=owner) as store, Journal(journal,owner) as log:
            record=log.read()
            if (validate(record)!='PREPARED' or record['transaction_id']!=transaction_id
                    or record['head']!=expected_head or store.active()[0]['active_release']!=record['source']):
                raise ValueError('unexpected transaction')
            args=(store,record['target'],qualification,ci,image)
            expected=record['events'][0]['evidence_sha256']
            if revalidate(*args,expected_sha256=expected)['status']!='PASS':
                raise ValueError('preparation changed')
            manifest,config=store.release(record['source'])
            path=Path(canonical_path)
            fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                checked_dir(fd,owner)
                approved=read_private(fd,path.name,owner)
                before=generation(manifest,invoke)
                if preflight(manifest,config,approved,invoke=invoke)['status']!='PASS':
                    raise ValueError('preflight rejected')
                root=os.open(backup_root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
                try:
                    checked_dir(root,owner)
                    os.mkdir(transaction_id,0o700,dir_fd=root)
                    os.fsync(root)
                    dest=os.open(transaction_id,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=root)
                    try:
                        checked_dir(dest,owner)
                        raw,proof=capture(manifest,invoke=invoke)
                        archive_hash=hashlib.sha256(raw).hexdigest()
                        if (proof['status']!='PASS' or proof['scope']!='pinned_container_backup_capture'
                                or proof['archive_sha256']!=archive_hash
                                or (proof['container_id'],proof['started_at'])!=before
                                or proof['image_id']!=manifest['image_id']
                                or proof['restore_verified'] is not True or proof['cleanup_verified'] is not True
                                or any(proof.get(k) is not False for k in
                                    ('activation_executed','startup_authorized','production_authorized','signed_attestation'))):
                            raise ValueError('capture rejected')
                        receipt=dict(schema_version=1,environment='REC',transaction_id=transaction_id,
                            source=record['source'],target=record['target'],image_id=manifest['image_id'],
                            container_id=before[0],started_at=before[1],archive_sha256=archive_hash,
                            encrypted=True,restore_verified=True,cleanup_verified=True,
                            production_authorized=False,startup_authorized=False,activation_executed=False)
                        if validate_receipt(receipt,transaction_id=transaction_id,source=record['source'],
                            target=record['target'],image_id=manifest['image_id'],container_id=before[0],
                            started_at=before[1],archive_sha256=archive_hash)['status']!='PASS':
                            raise ValueError('receipt rejected')
                        persist(dest,'archive.dsigbak',raw)
                        persist(dest,'receipt.json',canonical(receipt))
                        persist(dest,'provenance.json',canonical(proof))
                        if (read_private(fd,path.name,owner)!=approved
                                or preflight(manifest,config,approved,invoke=invoke)['status']!='PASS'
                                or generation(manifest,invoke)!=before
                                or revalidate(*args,expected_sha256=expected)['status']!='PASS'
                                or log.read()!=record):
                            raise ValueError('source changed')
                        updated=log.advance(transaction_id,expected_head,'BACKUP_VERIFIED',digest(receipt))
                    finally:
                        os.close(dest)
                finally:
                    os.close(root)
            finally:
                os.close(fd)
            return dict(status='PASS',scope='fresh_backup_rehearsal',receipt=receipt,
                        journal_head=updated['head'],signed_attestation=False,**FLAGS)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        return dict(status='BLOCKED',scope='fresh_backup_rehearsal',
                    manual_review_required=True,signed_attestation=False,**FLAGS)
