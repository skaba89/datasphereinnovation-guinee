"""Read-only operational REC preflight. Never starts or changes containers."""
import json
import re
import subprocess

from rec_promotion_plan import manifest_config

DOCKER = '/usr/bin/docker'
REC = 'dsig-rec-dsig-1'
PROD = 'dsig-prod-app-1'
CANONICAL = '/etc/dsig-rec/compose.rec.approved.json'


def command(args):
    return subprocess.run(args, check=True, capture_output=True, timeout=30,
                          env={'PATH':'/usr/bin:/bin','HOME':'/root','DOCKER_HOST':'unix:///var/run/docker.sock'}).stdout


def inspect(name, invoke):
    data = json.loads(invoke([DOCKER,'container','inspect',name]))
    if not isinstance(data,list) or len(data) != 1:
        raise ValueError('unexpected inspect result')
    return data[0]


def prod_containers(invoke):
    """Identity of every container, in any state, of the PROD project or holding its reserved name.

    An empty result is a proven absence: Docker answered both listings. Any error propagates.
    """
    found = set()
    for rule in ('label=com.docker.compose.project=dsig-prod', 'name=^/' + PROD + '$'):
        ids = invoke([DOCKER,'container','ls','--all','--quiet','--no-trunc','--filter',rule]).decode('ascii').split()
        if any(not re.fullmatch(r'[0-9a-f]{64}',i) for i in ids):
            raise ValueError('unexpected PROD listing')
        found.update(ids)
    return {i: inspect(i,invoke) for i in sorted(found)}


def prod_locked(containers):
    """PROD cannot be serving: no container at all, or only approved ones that never started."""
    return all(p['Id']==i and p['State']['Status']=='created' and p['State']['Running'] is False
               and p['Config']['Labels'].get('com.docker.compose.project')=='dsig-prod'
               and p['Config']['Labels'].get('com.docker.compose.service')=='app'
               for i,p in containers.items())


def preflight(manifest, raw, canonical_raw, *, invoke=command):
    checks = dict.fromkeys(('manifest','canonical_config','identity','health','isolation',
        'limits','networks','mounts','port','environment','candidate_prod_locked',
        'prod_port_closed','resources','stable_identity'),False)
    try:
        config = manifest_config(manifest,raw)
        checks['manifest'] = True
        checks['canonical_config'] = canonical_raw == raw
        service = config['services']['dsig']
        rec = inspect(REC,invoke)
        prod = prod_containers(invoke)
        cid = rec['Id']
        c = rec['Config']
        h = rec['HostConfig']
        labels = c['Labels']
        checks['identity'] = (bool(re.fullmatch(r'[0-9a-f]{64}',cid))
            and rec['Image'] == manifest['image_id']
            and labels.get('org.opencontainers.image.revision') == manifest['git_commit']
            and labels.get('com.docker.compose.project') == 'dsig-rec'
            and labels.get('com.docker.compose.service') == 'dsig'
            and labels.get('com.docker.compose.project.config_files') == CANONICAL
            and labels.get('com.docker.compose.project.working_dir') == '/etc/dsig-rec')
        checks['health'] = rec['State']['Status']=='running' and rec['State']['Health']['Status']=='healthy'
        checks['isolation'] = (c['User']=='10001:10001' and h['ReadonlyRootfs'] is True
            and h['Privileged'] is False and h['CapDrop']==['ALL'] and not h.get('CapAdd')
            and not h.get('Devices') and not h.get('DeviceRequests')
            and h.get('PidMode') != 'host' and h.get('IpcMode') != 'host'
            and any(v in ('no-new-privileges','no-new-privileges:true','no-new-privileges=true')
                    for v in h['SecurityOpt']))
        checks['limits'] = (h['Memory']==536870912 and h['NanoCpus']==2000000000 and h['PidsLimit']==128)
        networks = rec['NetworkSettings']['Networks']
        checks['networks'] = (set(networks)=={'dsig-rec_default','edge'}
                              and 'dsig-rec' in networks['edge']['Aliases'])
        mounts = {m['Destination']:m for m in rec['Mounts']}
        scanner = next(m for m in service['volumes'] if m['target']=='/run/dsig-clamav')
        checks['mounts'] = (len(rec['Mounts'])==2 and set(mounts)=={'/app/data','/run/dsig-clamav'}
            and mounts['/app/data']['Type']=='volume' and mounts['/app/data']['Name']=='dsig-rec_dsig-data'
            and mounts['/app/data']['RW'] is True and mounts['/run/dsig-clamav']['Type']=='bind'
            and mounts['/run/dsig-clamav']['Source']==scanner['source']
            and mounts['/run/dsig-clamav']['RW'] is False)
        checks['port'] = h['PortBindings']=={'8080/tcp':[{'HostIp':'127.0.0.1','HostPort':'8300'}]}
        env = c['Env']
        actual = dict(item.split('=',1) for item in env)
        checks['environment'] = len(actual)==len(env) and all(
            actual.get(k)==str(v) for k,v in service['environment'].items())
        checks['candidate_prod_locked'] = prod_locked(prod)
        sockets = invoke(['/usr/bin/ss','-H','-ltn','sport = :8320'])
        checks['prod_port_closed'] = not sockets.strip()
        memory = invoke(['/usr/bin/awk','/^MemAvailable:/ {print $2}','/proc/meminfo'])
        disk = invoke(['/usr/bin/df','-Pk','/var/lib/docker']).decode().splitlines()
        checks['resources'] = int(memory.strip()) >= 2*1024*1024 and int(disk[-1].split()[3]) >= 5*1024*1024
        rec2,prod2 = inspect(REC,invoke),prod_containers(invoke)
        checks['stable_identity'] = (rec2['Id']==cid and rec2['Image']==rec['Image']
            and rec2['State']['StartedAt']==rec['State']['StartedAt']
            and rec2['State']['Health']['Status']=='healthy'
            and set(prod2)==set(prod) and prod_locked(prod2))
    except (OSError,subprocess.SubprocessError,ValueError,KeyError,TypeError,AttributeError,IndexError,StopIteration):
        pass
    return {'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,
            'scope':'read_only_runtime_snapshot','activation_authorized':False,
            'activation_executed':False,'startup_authorized':False,'production_authorized':False}
