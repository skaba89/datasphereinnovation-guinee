"""Validate an isolated rehearsal container inspection, without Docker mutation.

This is a pure policy for a future create/inspect/start lifecycle.
An accepted observation is not a cleanup certificate or activation permit.
"""
import re
from rec_isolated_docker_plan import plan,FLAGS


def inspect_policy(record,source,target,observation,*,expected_head,container_id):
    checks=dict.fromkeys(('plan','identity','state','privileges','resources','network','storage','environment'),False)
    try:
        result=plan(record,source,target,expected_head=expected_head)
        checks['plan']=result['status']=='PASS'
        if not checks['plan']:
            raise ValueError('plan rejected')
        spec=result['spec']
        c=observation['Config']
        h=observation['HostConfig']
        checks['identity']=(bool(re.fullmatch(r'[0-9a-f]{64}',container_id))
            and observation['Id']==container_id and observation['Image']==spec['image_id']
            and observation['Name']=='/'+spec['name']
            and all(c['Labels'].get(k)==v for k,v in spec['labels'].items()))
        checks['state']=(observation['State']['Status']=='created'
            and observation['State']['Running'] is False)
        checks['privileges']=(c['User']==spec['user'] and h['ReadonlyRootfs'] is True
            and h['Privileged'] is False and h['CapDrop']==['ALL']
            and not h.get('CapAdd') and not h.get('Devices') and not h.get('DeviceRequests')
            and h.get('PidMode','')=='' and h.get('IpcMode')=='private'
            and h.get('SecurityOpt') in (['no-new-privileges'],['no-new-privileges:true'],['no-new-privileges=true']))
        checks['resources']=(h['Memory']==spec['memory_bytes'] and h['MemorySwap']==spec['memory_bytes']
            and h['NanoCpus']==spec['nano_cpus'] and h['PidsLimit']==spec['pids_limit'])
        checks['network']=(h['NetworkMode']=='none' and not h.get('PortBindings')
            and h['PublishAllPorts'] is False
            and set(observation['NetworkSettings']['Networks'])<= {'none'})
        checks['storage']=(not h.get('Binds') and not h.get('Mounts') and not h.get('VolumesFrom')
            and not c.get('Volumes') and h['Tmpfs']==spec['tmpfs']
            and all(m['Type']=='tmpfs' and m['Destination'] in spec['tmpfs']
                    for m in observation['Mounts']))
        env=c['Env']
        values=dict(e.split('=',1) for e in env)
        checks['environment']=(len(values)==len(env)
            and all(values.get(k)==v for k,v in spec['environment'].items())
            and not any(k.startswith('DSIG_') and k not in
                {'DSIG_ENV','DSIG_CONTAINER','DSIG_DB'} for k in values)
            and values.get('DSIG_DB','/app/data/requests.sqlite3')=='/app/data/requests.sqlite3')
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',checks=checks,
                scope='isolated_created_container_policy',runtime_inspected=False,
                cleanup_independently_verified=False,operational_permit=False,**FLAGS)


def absence_policy(container_id,observed_ids):
    """Only a successful, independently acquired complete inventory is valid."""
    valid=(isinstance(container_id,str) and re.fullmatch(r'[0-9a-f]{64}',container_id)
        and isinstance(observed_ids,list)
        and all(isinstance(i,str) and re.fullmatch(r'[0-9a-f]{64}',i) for i in observed_ids)
        and len(set(observed_ids))==len(observed_ids))
    return dict(status='PASS' if valid and container_id not in observed_ids else 'BLOCKED',
                scope='isolated_cleanup_inventory_policy',inventory_authenticated=False,
                cleanup_executed=False,**FLAGS)
