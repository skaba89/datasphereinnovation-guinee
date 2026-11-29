"""Read-only recovery diagnosis; never resumes or rolls back automatically."""
import re
import subprocess
from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry
from rec_transaction_journal import Journal,validate,digest
from rec_live_preflight import inspect,REC,PROD,command,DOCKER

def review(*,registry,lock,journal,owner=0,invoke=command):
    result=dict(status='BLOCKED',action='MANUAL_REQUIRED',scope='recovery_runtime_position',
                automatic_resume=False,rollback_executed=False,production_authorized=False)
    try:
        with exclusive_lock(lock,owner), Registry(registry,owner=owner) as store, Journal(journal,owner) as log:
            record=log.read()
            state=validate(record)
            pointer,raw=store.active()
            source=store.release(record['source'])
            target=store.release(record['target'])
            rec=inspect(REC,invoke)
            prod=inspect(PROD,invoke)
            if (prod['Config']['Labels'].get('com.docker.compose.project')!='dsig-prod'
                or prod['Config']['Labels'].get('com.docker.compose.service')!='app'
                or rec['Config']['Labels'].get('com.docker.compose.project')!='dsig-rec'
                or rec['Config']['Labels'].get('com.docker.compose.service')!='dsig'
                or prod['State']['Status']!='created' or prod['State']['Running'] is not False
                or invoke(['/usr/bin/ss','-H','-ltn','sport = :8320']).strip()):
                return result
            def position(revision):
                return 'SOURCE' if revision==record['source'] else 'TARGET' if revision==record['target'] else 'UNKNOWN'
            runtime='UNKNOWN'
            if source[0]['image_id']!=target[0]['image_id']:
                for release in (source[0],target[0]):
                    if (rec['Image']==release['image_id']
                        and rec['Config']['Labels'].get('org.opencontainers.image.revision')==release['git_commit']):
                        runtime=position(release['release_id'])
            if (not re.fullmatch(r'[0-9a-f]{64}',rec['Id'])
                or inspect(REC,invoke)!=rec or inspect(PROD,invoke)!=prod
                or invoke(['/usr/bin/ss','-H','-ltn','sport = :8320']).strip()
                or log.read()!=record or store.active()[1]!=raw
                or store.release(record['source'])!=source or store.release(record['target'])!=target):
                return result
            result.update(journal_state=state,journal_head=record['head'],
                          pointer_position=position(pointer['active_release']),runtime_position=runtime,
                          observation_sha256=digest([record['head'],pointer,rec['Id'],rec['Image'],runtime]))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
