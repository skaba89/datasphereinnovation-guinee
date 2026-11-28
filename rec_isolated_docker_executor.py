"""Isolated Docker rehearsal executor, not a live promotion adapter.

Only a fixed synthetic Python probe is executed; no caller-supplied command,
host mount, port, secret or persistent volume. Requires a trusted local
Docker daemon and qualified image. Not installed or exposed by a CLI.
"""
import json
import re
import subprocess

from rec_isolated_docker_plan import plan,FLAGS
from rec_live_preflight import DOCKER,command

PROBE = """import os, sqlite3, json
assert os.getuid() == 10001 and os.getgid() == 10001
assert os.environ.get('DSIG_ENV') == 'REC'
db=sqlite3.connect('/app/data/rehearsal.sqlite3')
db.execute('CREATE TABLE synthetic (id INTEGER PRIMARY KEY)')
db.execute('INSERT INTO synthetic VALUES (1)')
db.commit()
assert db.execute('SELECT id FROM synthetic').fetchall()==[(1,)]
assert db.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
db.close()
print(json.dumps({'status':'PASS','synthetic_sqlite':True}))
"""


def execute(record,source,target,*,expected_head,invoke=command):
    checks=dict.fromkeys(('plan','image','probe'),False)
    try:
        report=plan(record,source,target,expected_head=expected_head)
        checks['plan']=report['status']=='PASS'
        if not checks['plan']:
            raise ValueError('plan rejected')
        spec=report['spec']
        image=spec['image_id']
        inspected=json.loads(invoke([DOCKER,'image','inspect',image]))
        if not isinstance(inspected,list) or len(inspected)!=1:
            raise ValueError('image inspection rejected')
        obj=inspected[0]
        labels=obj['Config'].get('Labels') or {}
        checks['image']=(obj['Id']==image and labels.get('org.opencontainers.image.revision')==target['release_id']
            and labels.get('com.dsig.image.role')!='test-only'
            and not obj['Config'].get('Volumes'))
        if not checks['image']:
            raise ValueError('image rejected')
        args=[DOCKER,'run','--rm','--pull=never','--name',spec['name'],
              '--network=none','--read-only','--user=10001:10001',
              '--cap-drop=ALL','--security-opt=no-new-privileges',
              '--memory=512m','--memory-swap=512m','--cpus=2','--pids-limit=128',
              '--ipc=private','--no-healthcheck','--entrypoint=/usr/local/bin/python']
        for path,options in spec['tmpfs'].items():
            args.extend(['--tmpfs',path+':'+options])
        for key,value in spec['environment'].items():
            args.extend(['--env',key+'='+value])
        for key,value in spec['labels'].items():
            args.extend(['--label',key+'='+value])
        args.extend([image,'-I','-B','-c',PROBE])
        result=json.loads(invoke(args))
        checks['probe']=(set(result)=={'status','synthetic_sqlite'}
                         and result['status']=='PASS' and result['synthetic_sqlite'] is True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',checks=checks,
                scope='isolated_synthetic_probe',live_state_verified=False,
                cleanup_independently_verified=False,operational_permit=False,**FLAGS)
