"""Pure plan for an isolated Docker rehearsal, never for live REC or PROD.

No Docker calls, no host paths, no external network, no persistent volumes.
The resulting plan is not an authorization or an executable shell script.
"""
import re

from rec_transaction_journal import validate,digest

FLAGS=dict(activation_authorized=False,activation_executed=False,
           startup_authorized=False,production_authorized=False)


def plan(record,source,target,*,expected_head):
    try:
        if (validate(record)!='AUTHORIZED' or record['head']!=expected_head
                or source['release_id']!=record['source'] or target['release_id']!=record['target']
                or any(m['environment']!='REC' or m['production_authorized'] is not False
                       or m['startup_authorized'] is not False
                       or not re.fullmatch(r'sha256:[0-9a-f]{64}',m['image_id']) for m in (source,target))
                or source['image_id']==target['image_id']):
            raise ValueError('invalid rehearsal inputs')
        name='dsig-isolated-rehearsal-'+record['transaction_id']
        spec=dict(name=name,image_id=target['image_id'],network='none',read_only=True,
                  user='10001:10001',cap_drop=['ALL'],no_new_privileges=True,
                  memory_bytes=536870912,nano_cpus=2000000000,pids_limit=128,
                  published_ports=[],bind_mounts=[],named_volumes=[],
                  tmpfs={'/tmp':'rw,nosuid,nodev,noexec,size=256m',
                         '/app/data':'rw,nosuid,nodev,noexec,size=128m,uid=10001,gid=10001,mode=0700'},
                  environment={'DSIG_ENV':'REC','PYTHONDONTWRITEBYTECODE':'1'},
                  labels={'com.dsig.scope':'isolated-rehearsal',
                          'com.dsig.transaction':record['transaction_id']},
                  synthetic_data_only=True)
        return dict(status='PASS',scope='isolated_docker_plan_only',spec=spec,
                    plan_sha256=digest(spec),journal_head=expected_head,**FLAGS)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        return dict(status='BLOCKED',scope='isolated_docker_plan_only',**FLAGS)
