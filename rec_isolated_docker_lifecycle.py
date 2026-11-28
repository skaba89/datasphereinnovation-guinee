"""Isolated synthetic lifecycle. Never operates on existing containers.

Only the CID returned by a successful create, absent from the initial
inventory and bearing a fresh invocation label, is eligible for cleanup.
No recovery by mutable name after an ambiguous create failure.
"""
import json
import re
import secrets
import subprocess

from rec_isolated_docker_plan import plan,FLAGS
from rec_isolated_docker_executor import PROBE
from rec_isolated_runtime_policy import inspect_policy,absence_policy
from rec_live_preflight import DOCKER,command,inspect

ERRORS=(OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError)


def inventory(invoke):
    ids=invoke([DOCKER,'container','ls','--all','--quiet','--no-trunc']).decode().splitlines()
    if any(not re.fullmatch(r'[0-9a-f]{64}',i) for i in ids) or len(set(ids))!=len(ids):
        raise ValueError('invalid inventory')
    return ids


APPLICATION_COMMAND=['-I','-B','/app/rec_isolated_application_probe.py']
APPLICATION_RESULT=dict(status='PASS',health=True,ready=True,schema=True,
    sqlite_integrity=True,synthetic_data_only=True,production_authorized=False,
    activation_executed=False)


CONSOLIDATED_COMMAND=['-I','-B','/app/rec_consolidated_qualification.py']
CONSOLIDATED_RESULT=dict(status='PASS',scope='consolidated_synthetic_qualification',
    checks=dict(business=True,security=True),business_checks=33,security_tests=25,
    synthetic_data_only=True,production_authorized=False,activation_executed=False,
    operational_permit=False)


def exact_result(actual,expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(expected,dict):
        return set(actual)==set(expected) and all(exact_result(actual[k],v) for k,v in expected.items())
    return actual==expected


def qualification_command(args):
    # Only the fixed attached qualification gets the longer timeout.
    if args[1:4]==['container','start','--attach'] and len(args)==5:
        return subprocess.run(args,check=True,capture_output=True,timeout=180,
            env={'PATH':'/usr/bin:/bin','HOME':'/root','DOCKER_HOST':'unix:///var/run/docker.sock'}).stdout
    return command(args)


def execute(record,source,target,*,expected_head,invoke=command,application=False,consolidated=False):
    checks=dict.fromkeys(('plan','image','created','inspection','probe','cleanup'),False)
    workload=['-I','-B','-c',PROBE]
    scope='isolated_synthetic_lifecycle'
    cid=None
    owned=False
    attempted=False
    try:
        if type(application) is not bool or type(consolidated) is not bool or (application and consolidated):
            raise ValueError('invalid workload selector')
        if application:
            workload=APPLICATION_COMMAND.copy()
            scope='isolated_application_lifecycle'
        if consolidated:
            workload=CONSOLIDATED_COMMAND.copy()
            scope='isolated_consolidated_lifecycle'
            if invoke is command:
                invoke=qualification_command
        report=plan(record,source,target,expected_head=expected_head)
        checks['plan']=report['status']=='PASS'
        if not checks['plan']:
            raise ValueError('plan rejected')
        spec=report['spec']
        image=spec['image_id']
        objects=json.loads(invoke([DOCKER,'image','inspect',image]))
        if not isinstance(objects,list) or len(objects)!=1:
            raise ValueError('image inspection rejected')
        obj=objects[0]
        labels=obj['Config'].get('Labels') or {}
        checks['image']=(obj['Id']==image and labels.get('org.opencontainers.image.revision')==target['release_id']
            and labels.get('com.dsig.image.role')!='test-only' and not obj['Config'].get('Volumes'))
        if not checks['image']:
            raise ValueError('image rejected')
        initial=inventory(invoke)
        nonce=secrets.token_hex(32)
        args=[DOCKER,'container','create','--pull=never','--name',spec['name'],
              '--network=none','--read-only','--user=10001:10001','--cap-drop=ALL',
              '--security-opt=no-new-privileges','--memory=512m','--memory-swap=512m',
              '--cpus=2','--pids-limit=128','--ipc=private','--no-healthcheck',
              '--entrypoint=/usr/local/bin/python','--label','com.dsig.invocation='+nonce]
        for path,options in spec['tmpfs'].items():
            args.extend(['--tmpfs',path+':'+options])
        for key,value in spec['environment'].items():
            args.extend(['--env',key+'='+value])
        for key,value in spec['labels'].items():
            args.extend(['--label',key+'='+value])
        args.extend([image,*workload])
        attempted=True
        cid=invoke(args).decode().strip()
        if not re.fullmatch(r'[0-9a-f]{64}',cid) or cid in initial:
            raise ValueError('untrusted create identity')
        def ownership(obj):
            return (obj['Id']==cid and obj['Image']==image and obj['Name']=='/'+spec['name']
                    and obj['Config']['Labels'].get('com.dsig.invocation')==nonce
                    and all(obj['Config']['Labels'].get(k)==v for k,v in spec['labels'].items()))
        observed=inspect(cid,invoke)
        owned=ownership(observed)
        checks['created']=owned
        if not owned:
            raise ValueError('ownership rejected')
        checks['inspection']=(inspect_policy(record,source,target,observed,
            expected_head=expected_head,container_id=cid)['status']=='PASS'
            and observed['Config']['Entrypoint']==['/usr/local/bin/python']
            and observed['Config']['Cmd']==workload
            and observed['HostConfig']['RestartPolicy']['Name'] in ('','no'))
        if not checks['inspection']:
            raise ValueError('inspection rejected')
        result=json.loads(invoke([DOCKER,'container','start','--attach',cid]))
        expected_result=CONSOLIDATED_RESULT if consolidated else APPLICATION_RESULT if application else dict(status='PASS',synthetic_sqlite=True)
        finished=inspect(cid,invoke)
        checks['probe']=(ownership(finished) and finished['State']['Status']=='exited'
            and finished['State']['Running'] is False and finished['State']['ExitCode']==0
            and exact_result(result,expected_result))
    except ERRORS:
        pass
    finally:
        if owned:
            try:
                current=inventory(invoke)
                if cid in current:
                    if not ownership(inspect(cid,invoke)):
                        raise ValueError('cleanup ownership rejected')
                    invoke([DOCKER,'container','rm','--force',cid])
                checks['cleanup']=absence_policy(cid,inventory(invoke))['status']=='PASS'
            except ERRORS:
                pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',checks=checks,
                scope=scope,cleanup_independently_verified=checks['cleanup'],
                manual_review_required=attempted and not checks['cleanup'],
                operational_permit=False,live_state_verified=False,**FLAGS)
