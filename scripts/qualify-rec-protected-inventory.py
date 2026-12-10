"""Real protected-inventory rehearsal on a disposable GitHub-hosted runner.

Fixed REC names are allowed only on an initially empty Docker daemon.
All mutations concern freshly created, invocation-labelled fixtures.
"""
import json
import os
import re
import secrets
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rec_live_preflight import DOCKER,REC,command,inspect
from rec_isolated_docker_lifecycle import inventory
from rec_protected_service_inventory import observe as containers,compare as compare_containers
from rec_protected_docker_resources import observe as resources,compare as compare_resources,listing,inspect_resource,REC_VOLUME

LABEL='com.dsig.ci.inventory'


def docker(*args):
    return command([DOCKER,*args]).decode().strip()


def main():
    if (os.environ.get('GITHUB_ACTIONS')!='true'
        or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted'
        or os.environ.get('GITHUB_REPOSITORY')!='skaba89/datasphereinnovation-guinee'):
        raise ValueError('disposable hosted DSIG runner required')
    if len(sys.argv)!=2 or not re.fullmatch(r'sha256:[0-9a-f]{64}',sys.argv[1]):
        raise ValueError('immutable local image required')
    image=sys.argv[1]
    if inventory(command) or listing('volume',command):
        raise ValueError('nonempty runner')
    initial_networks=listing('network',command)
    if {inspect_resource('network',n,command)['Name'] for n in initial_networks}!={'bridge','host','none'}:
        raise ValueError('unexpected runner networks')
    nonce=secrets.token_hex(16)
    owned_containers=[]
    owned_networks=[]
    owned_volumes=[]
    label=LABEL+'='+nonce

    def create_network(name):
        key=docker('network','create','--label',label,name)
        obj=inspect_resource('network',key,command)
        if obj['Id']!=key or obj['Name']!=name or obj['Labels'].get(LABEL)!=nonce:
            raise ValueError('network ownership')
        owned_networks.append(key)
        return key

    def create_volume(name):
        key=docker('volume','create','--label',label,name)
        obj=inspect_resource('volume',key,command)
        if key!=name or obj['Labels'].get(LABEL)!=nonce:
            raise ValueError('volume ownership')
        owned_volumes.append(key)
        return key

    def create(name,vol,network,rec=False):
        args=['container','create','--pull=never','--name',name,'--label',label,
              '--network',network,'--read-only','--cap-drop','ALL',
              '--security-opt','no-new-privileges','--user','10001:10001',
              '--memory','128m','--pids-limit','32','--no-healthcheck',
              '--mount','type=volume,src='+vol+',dst=/fixture,readonly']
        if rec:
            args+=['--label','com.docker.compose.project=dsig-rec',
                   '--label','com.docker.compose.service=dsig']
        cid=docker(*args,'--entrypoint','/usr/local/bin/python',image,'-c','import signal, time; signal.signal(signal.SIGTERM, lambda *_: exit(0)); time.sleep(600)')
        obj=inspect(cid,command)
        if obj['Id']!=cid or obj['Config']['Labels'].get(LABEL)!=nonce or obj['Image']!=image:
            raise ValueError('container ownership')
        owned_containers.append(cid)
        docker('container','start',cid)
        if rec:
            docker('network','connect','dsig-rec_default',cid)
        return cid

    def remove(cid):
        if inspect(cid,command)['Config']['Labels'].get(LABEL)!=nonce:
            raise ValueError('cleanup ownership')
        docker('container','rm','--force',cid)
        owned_containers.remove(cid)

    def sample(cid):
        a,b=containers(cid),resources(cid)
        if a['status']!='PASS' or b['status']!='PASS':
            raise ValueError('real inventory rejected')
        return a['snapshot'],b['snapshot']

    try:
        create_network('edge')
        create_network('dsig-rec_default')
        create_volume(REC_VOLUME)
        other_volume=create_volume('dsig-ci-protected-'+nonce)
        other=create('dsig-ci-protected-'+nonce,other_volume,'edge')
        old=create(REC,REC_VOLUME,'edge',True)
        a,b=sample(old)
        remove(old)
        new=create(REC,REC_VOLUME,'edge',True)
        x,y=sample(new)
        if old==new or compare_containers(a,x,expected_old=old,expected_new=new)['status']!='PASS':
            raise ValueError('protected containers changed')
        if compare_resources(b,y,expected_old=old,expected_new=new)['status']!='PASS':
            raise ValueError('protected resources changed')
        # Deliberate change to the synthetic protected fixture must be detected.
        if inspect(other,command)['Config']['Labels'].get(LABEL)!=nonce:
            raise ValueError('restart ownership')
        docker('container','restart','--timeout','5',other)
        changed,_=sample(new)
        if compare_containers(x,changed,expected_old=new,expected_new=new)['status']!='BLOCKED':
            raise ValueError('protected restart not detected')
    finally:
        for cid in reversed(owned_containers.copy()):
            remove(cid)
        for key in reversed(owned_networks):
            if inspect_resource('network',key,command)['Labels'].get(LABEL)!=nonce:
                raise ValueError('network cleanup ownership')
            docker('network','rm',key)
        for name in reversed(owned_volumes):
            if inspect_resource('volume',name,command)['Labels'].get(LABEL)!=nonce:
                raise ValueError('volume cleanup ownership')
            docker('volume','rm',name)
    if inventory(command) or listing('volume',command) or listing('network',command)!=initial_networks:
        raise ValueError('fixture cleanup incomplete')
    print(json.dumps(dict(status='PASS',scope='hosted_synthetic_inventory_rehearsal',
        replacement_verified=True,protected_restart_detected=True,cleanup_verified=True,
        production_authorized=False,activation_executed=False,operational_permit=False)))


if __name__=='__main__':
    main()
