"""Read-only unified REC rehearsal preactivation review.

A PASS is an observation, not an activation permit. The lock is released
before returning. Operational callers must revalidate inside their own
critical section; no operational authorization is implemented here.
"""
import os
import subprocess
from pathlib import Path

from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry,checked_dir,read_private
from rec_transaction_journal import Journal,validate
from rec_promotion_evidence_binding import revalidate,FLAGS
from rec_persisted_backup_review import review as review_backup
from rec_approval_revalidation import review as review_approval
from rec_backup_journal_gate import generation
from rec_live_preflight import preflight,command,CANONICAL


def review(*,registry,lock,journal,backup_root,ledger,transaction_id,expected_head,
           qualification,ci,image,receipt,envelope,public_key,approved_pin,
           canonical_path=Path(CANONICAL),owner=0,invoke=command):
    checks=dict.fromkeys(('journal','preparation','runtime','backup','approval','stable'),False)
    try:
        with exclusive_lock(lock,owner), Registry(registry,owner=owner) as store, Journal(journal,owner) as log:
            record=log.read()
            pointer,pointer_raw=store.active()
            checks['journal']=(validate(record)=='AUTHORIZED' and record['transaction_id']==transaction_id
                and record['head']==expected_head and pointer['active_release']==record['source'])
            if not checks['journal']:
                raise ValueError('journal rejected')
            args=(store,record['target'],qualification,ci,image)
            expected=record['events'][0]['evidence_sha256']
            checks['preparation']=revalidate(*args,expected_sha256=expected)['status']=='PASS'
            if not checks['preparation']:
                raise ValueError('preparation rejected')
            source,config=store.release(record['source'])
            target,target_config=store.release(record['target'])
            path=Path(canonical_path)
            fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                checked_dir(fd,owner)
                approved=read_private(fd,path.name,owner)
                before=generation(source,invoke)
                checks['runtime']=(before==(receipt['container_id'],receipt['started_at'])
                    and preflight(source,config,approved,invoke=invoke)['status']=='PASS')
                if not checks['runtime']:
                    raise ValueError('runtime rejected')
                def backup_ok():
                    report=review_backup(record,backup_root,source,expected_head=expected_head,owner=owner)
                    return report['status']=='PASS' and report['archive_bytes_verified'] is True
                def approval_ok():
                    return review_approval(record,receipt,envelope,public_key,approved_pin=approved_pin,
                        ledger=ledger,target_manifest=target,source_manifest=source,
                        expected_head=expected_head)['status']=='PASS'
                checks['backup']=backup_ok()
                checks['approval']=approval_ok()
                if not checks['backup'] or not checks['approval']:
                    raise ValueError('backup or approval rejected')
                checks['stable']=(backup_ok() and read_private(fd,path.name,owner)==approved
                    and preflight(source,config,approved,invoke=invoke)['status']=='PASS'
                    and generation(source,invoke)==before
                    and revalidate(*args,expected_sha256=expected)['status']=='PASS'
                    and store.active()[1]==pointer_raw
                    and store.release(record['source'])==(source,config)
                    and store.release(record['target'])==(target,target_config)
                    and log.read()==record and approval_ok())
            finally:
                os.close(fd)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',checks=checks,
                scope='unified_rehearsal_preactivation_review',
                operational_permit=False,independent_restore_verified=False,
                lock_retained=False,**FLAGS)
