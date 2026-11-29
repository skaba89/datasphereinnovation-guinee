"""Export the exact qualified image on hosted CI, without registry publication.

The archive is a candidate only. Consumers must verify the completed main
run, artifact digest, archive manifest and loaded image identity.
"""
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rec_ci_qualification_evidence import bind,unique
from rec_isolated_docker_lifecycle import exact_result
from rec_docker_tar_policy import inspect as validate_tar

DOCKER='/usr/bin/docker'
LIMIT=1024*1024*1024


def inspect_image(image,commit):
    raw=subprocess.check_output([DOCKER,'image','inspect',image],timeout=30)
    rows=json.loads(raw,object_pairs_hook=unique)
    if type(rows) is not list or len(rows)!=1:
        raise ValueError('image inspection rejected')
    obj=rows[0]
    cfg=obj['Config']
    labels=cfg.get('Labels') or {}
    if (obj['Id']!=image or labels.get('org.opencontainers.image.revision')!=commit
        or labels.get('com.dsig.image.role')=='test-only' or cfg.get('Volumes')
        or cfg['User']!='10001:10001' or obj['Os']!='linux' or obj['Architecture']!='amd64'):
        raise ValueError('image identity rejected')
    return obj


def main():
    if (os.environ.get('GITHUB_ACTIONS')!='true'
        or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted'
        or os.environ.get('GITHUB_REPOSITORY')!='skaba89/datasphereinnovation-guinee'
        or os.environ.get('GITHUB_EVENT_NAME')!='push'
        or os.environ.get('GITHUB_REF')!='refs/heads/main'):
        raise ValueError('hosted main push only')
    evidence,output=sys.argv[1:]
    commit=os.environ['GITHUB_SHA']
    run=os.environ['GITHUB_RUN_ID']
    attempt=os.environ['GITHUB_RUN_ATTEMPT']
    evidence=Path(evidence)
    report=(evidence/'report.json').read_bytes()
    envelope=json.loads((evidence/'evidence.json').read_bytes(),object_pairs_hook=unique)
    image=envelope['ci_image_id']
    expected=bind(report,revision=commit,image=image,repository=os.environ['GITHUB_REPOSITORY'],
                  run_id=run,attempt=attempt,event='push',ref='refs/heads/main')
    if not exact_result(envelope,expected):
        raise ValueError('qualification evidence rejected')
    before=inspect_image(image,commit)
    root=Path(output)
    root.mkdir(mode=0o700,exist_ok=False)
    archive=root/'image.tar.gz'
    # Save by immutable ID, never by a mutable tag. Stream compression.
    with archive.open('xb') as out, gzip.GzipFile(fileobj=out,mode='wb',mtime=0,filename='') as zipped:
        with subprocess.Popen([DOCKER,'image','save',image],stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as proc:
            total=0
            try:
                while True:
                    chunk=proc.stdout.read(1024*1024)
                    if not chunk:
                        break
                    total+=len(chunk)
                    if total>LIMIT:
                        raise ValueError('image archive too large')
                    zipped.write(chunk)
                if proc.wait(timeout=30)!=0 or total==0:
                    raise ValueError('image export failed')
            finally:
                if proc.poll() is None:
                    proc.kill()
    with archive.open('rb') as stream:
        policy=validate_tar(stream,image_id=image,commit=commit,uncompressed_size=total)
    if (policy['status']!='PASS' or policy.get('layer_content_verified') is not True
        or set(policy['checks'])!={'members','manifest','config','layers','oci_index'}
        or any(v is not True for v in policy['checks'].values())):
        raise ValueError('export TAR policy rejected')
    after=inspect_image(image,commit)
    if not exact_result(before,after):
        raise ValueError('image inspection changed')
    sha=hashlib.sha256()
    with archive.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            sha.update(chunk)
    result=dict(schema_version=1,scope='ci_qualified_image_candidate',git_commit=commit,
                image_id=image,run_id=run,run_attempt=attempt,architecture='linux/amd64',
                archive_file='image.tar.gz',archive_size=archive.stat().st_size,
                archive_sha256=sha.hexdigest(),report_sha256=expected['report_sha256'],
                uncompressed_size=total,workflow_success_verified=False,
                operational_permit=False,production_authorized=False,activation_executed=False)
    with (root/'manifest.json').open('x',encoding='utf-8') as out:
        json.dump(result,out,sort_keys=True)
        out.write('\n')
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    try:
        main()
    except Exception:
        print('candidate image export blocked',file=sys.stderr)
        raise SystemExit(1)
