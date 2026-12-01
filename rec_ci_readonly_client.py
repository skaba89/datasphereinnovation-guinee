"""Bounded read-only GitHub REST metadata retrieval for DSIG.

No redirects, proxy, token persistence, arbitrary endpoint or operational
authorization. Artifact bytes are intentionally not downloaded here.
"""
import http.client
import json
import re
import ssl

from rec_ci_qualification_evidence import unique
from rec_ci_run_verification import REPOSITORY,verify,positive

HOST='api.github.com'
PREFIX='/repos/'+REPOSITORY+'/actions/'
MAX_RESPONSE=2097152
TIMEOUT=15


def retrieve(token,*,commit,run_id,attempt,connection_factory=http.client.HTTPSConnection):
    checks=dict(metadata_retrieved=False,metadata_policy=False,stable_run=False)
    result=dict(status='BLOCKED',scope='ci_readonly_metadata_transport',checks=checks,
                metadata_authenticated=False,artifact_bytes_verified=False,
                provenance_authenticated=False,vps_image_equivalence_verified=False,
                operational_permit=False,production_authorized=False,activation_executed=False)
    if (not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_]{20,512}',token)
        or not isinstance(commit,str) or not re.fullmatch(r'[0-9a-f]{40}',commit)
        or not positive(run_id) or not positive(attempt)):
        return result

    def get(path):
        connection=connection_factory(HOST,443,timeout=TIMEOUT,context=ssl.create_default_context())
        try:
            connection.request('GET',PREFIX+path,headers={
                'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json',
                'X-GitHub-Api-Version':'2022-11-28','User-Agent':'DSIG-REC-evidence'})
            response=connection.getresponse()
            if response.status!=200:
                raise ValueError('unexpected HTTP status')
            raw=response.read(MAX_RESPONSE+1)
            if len(raw)>MAX_RESPONSE:
                raise ValueError('response too large')
            data=json.loads(raw,object_pairs_hook=unique)
            if type(data) is not dict:
                raise ValueError('invalid response')
            return data
        finally:
            connection.close()

    try:
        path=f'runs/{run_id}'
        run=get(path)
        jobs=get(path+f'/attempts/{attempt}/jobs?per_page=100')
        artifacts=get(path+f'/artifacts?per_page=100&name=dsig-rec-qualification-{run_id}-{attempt}')
        rows=artifacts['artifacts']
        if type(artifacts['total_count']) is not int or artifacts['total_count']!=1 or type(rows) is not list or len(rows)!=1:
            raise ValueError('ambiguous artifact')
        artifact=rows[0]
        checks['metadata_retrieved']=True
        policy=verify(run,jobs,artifact,commit=commit,run_id=run_id,attempt=attempt)
        checks['metadata_policy']=policy['status']=='PASS'
        if not checks['metadata_policy']:
            return result
        again=get(path)
        keys=('id','run_attempt','head_sha','path','event','head_branch','status','conclusion',
              'repository','head_repository')
        checks['stable_run']=all(run[k]==again[k] for k in keys)
        if not checks['stable_run']:
            return result
        result.update(status='PASS',metadata_authenticated=connection_factory is http.client.HTTPSConnection,
                      artifact_id=artifact['id'],artifact_digest=artifact['digest'],
                      artifact_size=artifact['size_in_bytes'],git_commit=commit,
                      run_id=run_id,run_attempt=attempt,
                      jobs=[dict(id=j['id'],name=j['name'],conclusion=j['conclusion'])
                            for j in jobs['jobs']])
    except Exception:
        pass
    return result
