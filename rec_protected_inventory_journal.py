"""Bind protected Docker snapshots to a rehearsal journal without changing its schema.

The baseline is a sidecar bound to an AUTHORIZED journal head. No journal
transition is performed; a future orchestrator must bind its digest.
Caller holds the global lock for all operations. No Docker mutations.
"""
import os
import re
import subprocess

from rec_transaction_journal import canonical,digest,validate
from rec_registry_reader import read_private,decode
from rec_protected_service_inventory import observe as containers,compare as compare_containers
from rec_protected_docker_resources import observe as resources,compare as compare_resources
from rec_backup_journal_gate import generation
from rec_live_preflight import command

NAME='protected-inventory.json'
FLAGS=dict(operational_permit=False,production_authorized=False,activation_executed=False,
           startup_authorized=False,continuous_availability_verified=False,
           volume_data_integrity_verified=False)
ERRORS=(OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError)


def capture(record,source,*,invoke=command):
    if validate(record)!='AUTHORIZED' or source['release_id']!=record['source']:
        raise ValueError('unexpected source transaction')
    cid,started=generation(source,invoke)
    a=containers(cid,invoke=invoke)
    b=resources(cid,invoke=invoke)
    if a['status']!='PASS' or b['status']!='PASS':
        raise ValueError('inventory rejected')
    if generation(source,invoke)!=(cid,started) or containers(cid,invoke=invoke)!=a or resources(cid,invoke=invoke)!=b:
        raise ValueError('inventory changed')
    return dict(schema_version=1,transaction_id=record['transaction_id'],
        source=record['source'],target=record['target'],authorized_head=record['head'],
        source_container_id=cid,source_started_at=started,
        containers=a['snapshot'],resources=b['snapshot'],**FLAGS)


def persist(journal,record,baseline):
    """Exclusive sidecar write, without a journal transition.

    An interrupted write leaves a blocking sidecar for manual review.
    Never overwrite or remove an existing baseline automatically.
    """
    if journal.read()!=record or validate(record)!='AUTHORIZED':
        raise ValueError('stale transaction')
    if (baseline['transaction_id']!=record['transaction_id']
        or baseline['source']!=record['source'] or baseline['target']!=record['target']
        or baseline['authorized_head']!=record['head']):
        raise ValueError('baseline identity mismatch')
    raw=canonical(baseline)
    if len(raw)>4*1024*1024:
        raise ValueError('baseline too large')
    fd=os.open(NAME,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=journal.fd)
    with os.fdopen(fd,'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.fsync(journal.fd)
    if decode(read_private(journal.fd,NAME,journal.owner))!=baseline:
        raise ValueError('baseline persistence mismatch')
    return dict(status='PASS',baseline_sha256=digest(baseline),journal_head=record['head'],**FLAGS)


def review(journal,*,expected_head,expected_baseline_sha256,source,invoke=command):
    try:
        record=journal.read()
        if validate(record)!='AUTHORIZED' or record['head']!=expected_head or source['release_id']!=record['source']:
            raise ValueError('unexpected transaction')
        baseline=decode(read_private(journal.fd,NAME,journal.owner))
        if (expected_baseline_sha256!=digest(baseline)
            or baseline['transaction_id']!=record['transaction_id']
            or baseline['source']!=record['source'] or baseline['target']!=record['target']
            or baseline['authorized_head']!=record['head']
            or any(baseline[k] is not False for k in FLAGS)):
            raise ValueError('baseline binding rejected')
        cid,started=generation(source,invoke)
        old=baseline['source_container_id']
        if (cid,started)!=(old,baseline['source_started_at']):
            raise ValueError('source generation changed')
        a=containers(cid,invoke=invoke)
        b=resources(cid,invoke=invoke)
        if a['status']!='PASS' or b['status']!='PASS':
            raise ValueError('inventory rejected')
        if (compare_containers(baseline['containers'],a['snapshot'],expected_old=old,expected_new=cid)['status']!='PASS'
            or compare_resources(baseline['resources'],b['snapshot'],expected_old=old,expected_new=cid)['status']!='PASS'
            or generation(source,invoke)!=(cid,started) or containers(cid,invoke=invoke)!=a
            or resources(cid,invoke=invoke)!=b or journal.read()!=record
            or decode(read_private(journal.fd,NAME,journal.owner))!=baseline):
            raise ValueError('protected inventory changed')
        return dict(status='PASS',scope='protected_inventory_rehearsal_review',
                    baseline_sha256=digest(baseline),journal_head=expected_head,**FLAGS)
    except ERRORS:
        return dict(status='BLOCKED',scope='protected_inventory_rehearsal_review',**FLAGS)
