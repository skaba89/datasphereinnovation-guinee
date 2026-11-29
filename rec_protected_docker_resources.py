"""Read-only Docker volume/network inventory for REC promotion review.

Only REC endpoint membership may change on the two approved networks.
All resource definitions, including the REC data volume, remain protected.
Caller must hold the cooperative deployment lock.
"""
import json
import re
import subprocess

from rec_live_preflight import DOCKER,command
from rec_transaction_journal import digest
from rec_protected_service_inventory import CID

REC_NETWORKS={'edge','dsig-rec_default'}
REC_VOLUME='dsig-rec_dsig-data'


def listing(kind,invoke):
    args=[DOCKER,kind,'ls','--quiet']
    if kind=='network':
        args.append('--no-trunc')
    rows=invoke(args).decode().splitlines()
    pattern=CID if kind=='network' else r'[A-Za-z0-9][A-Za-z0-9_.-]*'
    if len(set(rows))!=len(rows) or any(not re.fullmatch(pattern,x) for x in rows):
        raise ValueError('invalid resource inventory')
    return sorted(rows)


def inspect_resource(kind,key,invoke):
    rows=json.loads(invoke([DOCKER,kind,'inspect',key]))
    if type(rows) is not list or len(rows)!=1 or type(rows[0]) is not dict:
        raise ValueError('invalid resource inspection')
    return rows[0]


def snapshot(rec_id,*,invoke=command):
    if not isinstance(rec_id,str) or not re.fullmatch(CID,rec_id):
        raise ValueError('invalid REC identity')
    volumes=listing('volume',invoke)
    networks=listing('network',invoke)
    if REC_VOLUME not in volumes:
        raise ValueError('REC data volume absent')
    v={}
    n={}
    rec_networks=set()
    for name in volumes:
        obj=inspect_resource('volume',name,invoke)
        if obj['Name']!=name:
            raise ValueError('volume identity mismatch')
        # Hash metadata; never expose mountpoints, labels or driver options.
        v[name]=digest(obj)
    for key in networks:
        obj=inspect_resource('network',key,invoke)
        if obj['Id']!=key or not isinstance(obj['Name'],str):
            raise ValueError('network identity mismatch')
        name=obj['Name']
        members=obj.get('Containers') or {}
        if type(members) is not dict or any(not re.fullmatch(CID,x) for x in members):
            raise ValueError('invalid network members')
        if rec_id in members:
            if name not in REC_NETWORKS or name in rec_networks:
                raise ValueError('unexpected REC network')
            rec_networks.add(name)
        # Preserve every other endpoint and every network definition field.
        normalized=dict(obj,Containers={k:x for k,x in members.items() if k!=rec_id})
        n[key]=digest(normalized)
    if rec_networks!=REC_NETWORKS:
        raise ValueError('missing REC network membership')
    if volumes!=listing('volume',invoke) or networks!=listing('network',invoke):
        raise ValueError('resource inventory changed')
    return dict(schema_version=1,rec_id=rec_id,volumes=v,networks=n)


def observe(rec_id,*,invoke=command):
    try:
        first=snapshot(rec_id,invoke=invoke)
        if first!=snapshot(rec_id,invoke=invoke):
            raise ValueError('unstable resource inventory')
        return dict(status='PASS',snapshot=first,snapshot_sha256=digest(first),
                    operational_permit=False,production_authorized=False,activation_executed=False)
    except (ValueError,TypeError,KeyError,AttributeError,OSError,subprocess.SubprocessError):
        return dict(status='BLOCKED',operational_permit=False,
                    production_authorized=False,activation_executed=False)


def compare(before,after,*,expected_old,expected_new):
    checks=dict(identity=False,volumes=False,networks=False)
    try:
        if any(set(s)!= {'schema_version','rec_id','volumes','networks'}
               or type(s['schema_version']) is not int or s['schema_version']!=1
               for s in (before,after)):
            raise ValueError('invalid snapshot')
        checks['identity']=(all(isinstance(x,str) and re.fullmatch(CID,x)
            for x in (expected_old,expected_new))
            and before['rec_id']==expected_old and after['rec_id']==expected_new)
        for field in ('volumes','networks'):
            a,b=before[field],after[field]
            checks[field]=(type(a) is dict and type(b) is dict and bool(a)
                and all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{64}',x) for x in a.values())
                and a==b)
        checks['volumes']=checks['volumes'] and REC_VOLUME in before['volumes']
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',checks=checks,
                scope='protected_docker_resource_comparison',
                volume_data_integrity_verified=False,continuous_availability_verified=False,
                operational_permit=False,production_authorized=False,activation_executed=False)
