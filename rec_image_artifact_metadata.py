"""Pure review of the distribution artifact metadata; no network or loading."""
import re
from rec_ci_run_verification import verify,positive

def review(run,jobs,qualification,artifact,*,commit,run_id,attempt):
    checks=dict(ci=False,export_steps=False,image_artifact=False)
    try:
        checks['ci']=verify(run,jobs,qualification,commit=commit,run_id=run_id,attempt=attempt)['status']=='PASS'
        docker=next(j for j in jobs['jobs'] if j['name']=='docker-smoke')
        names={'Export qualified immutable REC candidate image','Preserve immutable REC candidate image'}
        steps=[s for s in docker['steps'] if s['name'] in names]
        checks['export_steps']=len(steps)==2 and {s['name'] for s in steps}==names and all(s['status']=='completed' and s['conclusion']=='success' for s in steps)
        checks['image_artifact']=(positive(artifact['id']) and artifact['id']!=qualification['id']
            and artifact['name']==f'dsig-rec-image-{run_id}-{attempt}'
            and artifact['expired'] is False and positive(artifact['size_in_bytes'])
            and artifact['size_in_bytes']<=1024**3+1024**2
            and bool(re.fullmatch(r'sha256:[0-9a-f]{64}',artifact['digest']))
            and artifact['workflow_run']['id']==run_id
            and artifact['workflow_run']['head_sha']==commit
            and artifact['workflow_run']['head_branch']=='main')
    except (ValueError,TypeError,KeyError,AttributeError,StopIteration):
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',checks=checks,
                metadata_authenticated=False,image_loaded=False,operational_permit=False,
                production_authorized=False,activation_executed=False)
