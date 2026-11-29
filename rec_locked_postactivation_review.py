"""Collect read-only REC evidence under the shared lock; no promotion."""
from pathlib import Path
import os
import subprocess
from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry, checked_dir, read_private, decode
from rec_transaction_journal import Journal, validate, digest
from rec_protected_inventory_journal import NAME
from rec_protected_service_inventory import observe as containers
from rec_protected_docker_resources import observe as resources
from rec_live_preflight import command, inspect, REC, CANONICAL
from rec_postactivation_integrated_review import review

def collect(*, registry, lock, journal, expected_head, expected_baseline_sha256,
            canonical_path=Path(CANONICAL), owner=0, invoke=command):
    blocked=dict(status='BLOCKED',scope='locked_postactivation_review',
                 operational_permit=False,production_authorized=False,
                 activation_executed=False,volume_data_integrity_verified=False)
    try:
        with exclusive_lock(lock,owner), Registry(registry,owner=owner) as store, Journal(journal,owner) as log:
            record=log.read()
            if validate(record)!='VERIFYING' or record['head']!=expected_head:
                return blocked
            pointer,pointer_raw=store.active()
            if pointer['active_release']!=record['source']:
                return blocked
            manifest,raw=store.release(record['target'])
            baseline_raw=read_private(log.fd,NAME,owner)
            baseline=decode(baseline_raw)
            if digest(baseline)!=expected_baseline_sha256:
                return blocked
            path=Path(canonical_path)
            fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                checked_dir(fd,owner)
                canonical=read_private(fd,path.name,owner)
                first=inspect(REC,invoke)
                cid=first['Id']
                generation=(cid,first['Image'],first['State']['StartedAt'])
                a,b=containers(cid,invoke=invoke),resources(cid,invoke=invoke)
                if a['status']!='PASS' or b['status']!='PASS':
                    return blocked
                result=review(record,manifest,raw,canonical,baseline,a['snapshot'],b['snapshot'],
                              expected_baseline_sha256=expected_baseline_sha256,invoke=invoke)
                last=inspect(REC,invoke)
                if (result['status']!='PASS'
                    or (last['Id'],last['Image'],last['State']['StartedAt'])!=generation
                    or containers(cid,invoke=invoke)!=a or resources(cid,invoke=invoke)!=b
                    or store.active()[1]!=pointer_raw or store.release(record['target'])!=(manifest,raw)
                    or log.read()!=record or read_private(log.fd,NAME,owner)!=baseline_raw
                    or read_private(fd,path.name,owner)!=canonical):
                    return blocked
                return dict(result,scope='locked_postactivation_review',lock_retained=False)
            finally:
                os.close(fd)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        return blocked
