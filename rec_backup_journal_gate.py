"""Bind a verified archive to observed REC runtime and rehearsal journal.

Observations come from Docker inspection, but cannot prove archive provenance.
No runtime mutation, backup creation, or operational authorization.
"""
import re
import subprocess
from pathlib import Path
import os

from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry,checked_dir,read_private
from rec_transaction_journal import Journal,validate,digest
from rec_promotion_evidence_binding import revalidate,FLAGS
from rec_backup_receipt_generation import generate
from rec_live_preflight import inspect,preflight,command,REC,CANONICAL


def generation(manifest,invoke):
    obj=inspect(REC,invoke)
    labels=obj['Config']['Labels']
    state=obj['State']
    cid=obj['Id']
    started=state['StartedAt']
    if (not re.fullmatch(r'[0-9a-f]{64}',cid)
            or not isinstance(started,str) or not started
            or obj['Image']!=manifest['image_id']
            or labels.get('org.opencontainers.image.revision')!=manifest['git_commit']
            or labels.get('com.docker.compose.project')!='dsig-rec'
            or labels.get('com.docker.compose.service')!='dsig'
            or state['Status']!='running' or state['Health']['Status']!='healthy'):
        raise ValueError('source generation rejected')
    return cid,started


def bind(*,registry,lock,journal,transaction_id,expected_head,qualification,ci,image,
         archive,active,served,canonical_path=Path(CANONICAL),owner=0,invoke=command):
    try:
        with exclusive_lock(lock,owner), Registry(registry,owner=owner) as store, Journal(journal,owner) as log:
            record=log.read()
            if (validate(record)!='PREPARED' or record['transaction_id']!=transaction_id
                    or record['head']!=expected_head
                    or store.active()[0]['active_release']!=record['source']):
                raise ValueError('unexpected transaction')
            args=(store,record['target'],qualification,ci,image)
            expected=record['events'][0]['evidence_sha256']
            if revalidate(*args,expected_sha256=expected)['status']!='PASS':
                raise ValueError('preparation changed')
            manifest,raw=store.release(record['source'])
            path=Path(canonical_path)
            fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                checked_dir(fd,owner)
                canonical=read_private(fd,path.name,owner)
                before=generation(manifest,invoke)
                if preflight(manifest,raw,canonical,invoke=invoke)['status']!='PASS':
                    raise ValueError('preflight rejected')
                proof=generate(record,archive,active=active,served=served,
                               image_id=manifest['image_id'],container_id=before[0],
                               started_at=before[1],owner=owner)
                if (generation(manifest,invoke)!=before
                        or read_private(fd,path.name,owner)!=canonical
                        or preflight(manifest,raw,canonical,invoke=invoke)['status']!='PASS'
                        or generation(manifest,invoke)!=before
                        or revalidate(*args,expected_sha256=expected)['status']!='PASS'
                        or log.read()!=record):
                    raise ValueError('source changed')
            finally:
                os.close(fd)
            receipt=proof['receipt']
            updated=log.advance(transaction_id,expected_head,'BACKUP_VERIFIED',digest(receipt))
            return dict(status='PASS',scope='rehearsal_backup_binding',receipt=receipt,
                        journal_head=updated['head'],archive_provenance_authenticated=False,**FLAGS)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        return dict(status='BLOCKED',scope='rehearsal_backup_binding',
                    archive_provenance_authenticated=False,**FLAGS)
