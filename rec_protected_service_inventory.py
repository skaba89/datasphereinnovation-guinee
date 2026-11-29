"""Read-only protected Docker inventory for a future REC transaction.

Caller must hold the cooperative deployment lock. No commands mutate Docker.
Snapshots are observations, not proof of uninterrupted availability or data integrity.
"""
import json
import re
import subprocess

from rec_live_preflight import DOCKER,REC,command,inspect
from rec_isolated_docker_lifecycle import inventory
from rec_transaction_journal import digest

CID=r'[0-9a-f]{64}'
IMAGE=r'sha256:[0-9a-f]{64}'


def snapshot(rec_id,*,invoke=command):
    if not isinstance(rec_id,str) or not re.fullmatch(CID,rec_id):
        raise ValueError('invalid REC identity')
    before=sorted(inventory(invoke))
    if rec_id not in before:
        raise ValueError('REC absent')
    protected={}
    rec_count=0
    for cid in before:
        obj=inspect(cid,invoke)
        if obj['Id']!=cid:
            raise ValueError('container identity changed')
        labels=obj['Config'].get('Labels') or {}
        is_rec=(obj['Name']=='/'+REC
                and labels.get('com.docker.compose.project')=='dsig-rec'
                and labels.get('com.docker.compose.service')=='dsig')
        if cid==rec_id:
            if not is_rec:
                raise ValueError('REC identity mismatch')
            rec_count+=1
            continue
        if is_rec or obj['Name']=='/'+REC:
            raise ValueError('ambiguous REC identity')
        state=obj['State']
        if not re.fullmatch(IMAGE,obj['Image']) or type(state['Running']) is not bool:
            raise ValueError('invalid protected identity')
        # Do not return environment, host paths, labels or inspect output.
        # Docker inspect may return the same mounts in a different order.
        # Preserve every attribute and multiplicity; normalize only the list order.
        mounts=obj['Mounts']
        if type(mounts) is not list or any(type(m) is not dict for m in mounts):
            raise ValueError('invalid protected mounts')
        topology=dict(networks=obj['NetworkSettings']['Networks'],
                      mounts=sorted(mounts,key=lambda m: json.dumps(m,sort_keys=True,
                          separators=(',',':'),ensure_ascii=True,allow_nan=False)),
                      ports=obj['HostConfig']['PortBindings'])
        protected[cid]=dict(image=obj['Image'],name_sha256=digest(obj['Name']),
            started_at=state['StartedAt'],status=state['Status'],running=state['Running'],
            restart_count=obj['RestartCount'],topology_sha256=digest(topology))
    if rec_count!=1 or sorted(inventory(invoke))!=before:
        raise ValueError('inventory changed')
    return dict(schema_version=1,rec_id=rec_id,protected=protected)


def compare(before,after,*,expected_old,expected_new):
    checks=dict(rec_identity=False,protected_identity=False,protected_state=False)
    try:
        checks['rec_identity']=(all(isinstance(x,str) and re.fullmatch(CID,x)
            for x in (expected_old,expected_new))
            and before['rec_id']==expected_old and after['rec_id']==expected_new
            and expected_old not in before['protected'] and expected_new not in after['protected'])
        checks['protected_identity']=set(before['protected'])==set(after['protected'])
        checks['protected_state']=checks['protected_identity'] and before['protected']==after['protected']
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',checks=checks,
                scope='protected_container_snapshot_comparison',operational_permit=False,
                continuous_availability_verified=False,volume_data_integrity_verified=False,
                production_authorized=False,activation_executed=False)


def observe(rec_id,*,invoke=command):
    try:
        first=snapshot(rec_id,invoke=invoke)
        second=snapshot(rec_id,invoke=invoke)
        if first!=second:
            raise ValueError('unstable inventory')
        return dict(status='PASS',snapshot=first,snapshot_sha256=digest(first),
                    operational_permit=False,production_authorized=False,activation_executed=False)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        return dict(status='BLOCKED',operational_permit=False,
                    production_authorized=False,activation_executed=False)
