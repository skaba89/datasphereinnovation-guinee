"""Pure verification of independently obtained GitHub REST metadata.

The caller must authenticate the API transport and artifact download. This
module does not turn caller-supplied JSON into authenticated provenance.
"""
import re

REPOSITORY='skaba89/datasphereinnovation-guinee'
JOBS=frozenset(('regression (3.10)','regression (3.12)','browser-acceptance',
                'docker-smoke','public-docker-smoke'))
STEPS=frozenset(('Qualify consolidated REC workload in real isolated Docker',
                 'Preserve consolidated REC qualification evidence'))


def positive(value):
    return type(value) is int and value>0


def verify(run,jobs,artifact,*,commit,run_id,attempt):
    checks=dict.fromkeys(('run_identity','main_push','run_success','jobs_exact',
                         'jobs_success','qualification_steps','artifact_identity'),False)
    try:
        if not re.fullmatch(r'[0-9a-f]{40}',commit) or not positive(run_id) or not positive(attempt):
            raise ValueError('invalid expected identity')
        checks['run_identity']=(type(run['id']) is int and run['id']==run_id
            and type(run['run_attempt']) is int and run['run_attempt']==attempt
            and run['head_sha']==commit and run['path']=='.github/workflows/ci.yml'
            and run['repository']['full_name']==REPOSITORY
            and run['head_repository']['full_name']==REPOSITORY)
        checks['main_push']=run['event']=='push' and run['head_branch']=='main'
        checks['run_success']=run['status']=='completed' and run['conclusion']=='success'
        rows=jobs['jobs']
        checks['jobs_exact']=(type(jobs['total_count']) is int and jobs['total_count']==len(rows)==5
            and {j['name'] for j in rows}==JOBS and all(positive(j['id']) for j in rows)
            and len({j['id'] for j in rows})==5)
        checks['jobs_success']=checks['jobs_exact'] and all(
            type(j['run_id']) is int and j['run_id']==run_id
            and type(j['run_attempt']) is int and j['run_attempt']==attempt
            and j['head_sha']==commit and j['status']=='completed'
            and j['conclusion']=='success' for j in rows)
        docker=next(j for j in rows if j['name']=='docker-smoke')
        steps=[s for s in docker['steps'] if s['name'] in STEPS]
        checks['qualification_steps']=(len(steps)==2 and {s['name'] for s in steps}==STEPS
            and all(s['status']=='completed' and s['conclusion']=='success' for s in steps))
        checks['artifact_identity']=(positive(artifact['id'])
            and artifact['name']==f'dsig-rec-qualification-{run_id}-{attempt}'
            and artifact['expired'] is False
            and bool(re.fullmatch(r'sha256:[0-9a-f]{64}',artifact['digest']))
            and positive(artifact['size_in_bytes']) and artifact['size_in_bytes']<=1048576
            and artifact['workflow_run']['id']==run_id
            and artifact['workflow_run']['head_sha']==commit
            and artifact['workflow_run']['head_branch']=='main')
    except (ValueError,KeyError,TypeError,AttributeError,StopIteration):
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',checks=checks,
                scope='ci_metadata_policy',metadata_authenticated=False,
                artifact_bytes_verified=False,provenance_authenticated=False,
                vps_image_equivalence_verified=False,operational_permit=False,
                production_authorized=False,activation_executed=False)
