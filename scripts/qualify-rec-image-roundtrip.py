"""Hosted CI roundtrip of a fresh, untagged synthetic image; never use on VPS."""
import os
import sys
import json
import re
import subprocess
import tempfile
import gzip
import tarfile
import secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rec_docker_tar_policy import inspect
from rec_historical_image_inventory import observe,compare

DOCKER='/usr/bin/docker'

def run(*args,**kw):
    return subprocess.run([DOCKER,*args],check=True,timeout=120,capture_output=True,**kw).stdout

def main():
    if (os.environ.get('GITHUB_ACTIONS')!='true'
        or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted'
        or os.environ.get('GITHUB_REPOSITORY')!='skaba89/datasphereinnovation-guinee'):
        raise ValueError('hosted CI only')
    commit=os.environ['GITHUB_SHA']
    if not re.fullmatch(r'[0-9a-f]{40}',commit):
        raise ValueError('invalid revision')
    # A fresh scratch image is used rather than removing the qualified image.
    # No container start, no existing image deletion, no external pull.
    with tempfile.TemporaryDirectory(prefix='dsig-load-fixture-') as tmp:
        root=Path(tmp)
        # Import a unique rootfs directly: no BuildKit index/attestations or
        # build-generated descriptor annotations. Docker still performs the
        # real save/load roundtrip and the strict policy sees the raw archive.
        nonce=secrets.token_hex(16)
        (root/'fixture').write_text('synthetic REC import fixture '+nonce+'\n')
        rootfs=root/'rootfs.tar'
        with tarfile.open(rootfs,'x') as tar:
            tar.add(root/'fixture',arcname='fixture',recursive=False)
        tag='dsig-ci-load-fixture:'+nonce
        original=observe()
        if original['status']!='PASS':
            raise ValueError('initial inventory unavailable')
        run('image','import','--platform','linux/amd64',
            '--change','USER 10001:10001',
            '--change','LABEL org.opencontainers.image.revision='+commit,
            str(rootfs),tag)
        image=run('image','inspect','--format','{{.Id}}',tag).decode().strip()
        if not re.fullmatch(r'sha256:[0-9a-f]{64}',image):
            raise ValueError('invalid fixture image')
        if image in original['images']:
            raise ValueError('fixture identity already exists')
        raw=root/'fixture.tar'
        with raw.open('xb') as stream:
            subprocess.run([DOCKER,'image','save',image],stdout=stream,check=True,timeout=120)
        if not 0<raw.stat().st_size<=16*1024*1024:
            raise ValueError('fixture size')
        archive=root/'fixture.tar.gz'
        with raw.open('rb') as source,gzip.open(archive,'xb') as dest:
            while chunk:=source.read(65536):
                dest.write(chunk)
        with archive.open('rb') as stream:
            result=inspect(stream,image_id=image,commit=commit,uncompressed_size=raw.stat().st_size)
        if result['status']!='PASS' or result.get('layer_content_verified') is not True:
            raise ValueError('fixture TAR rejected: '+json.dumps({
                'failure_reason':result.get('failure_reason','unknown'),
                'checks':result.get('checks',{})},sort_keys=True))
        # Confirm the image and tag are exclusively our fixture before removal.
        data=json.loads(run('image','inspect',image))[0]
        if data['RepoTags']!=[tag] or data['Config']['Labels']['org.opencontainers.image.revision']!=commit:
            raise ValueError('fixture ownership rejected')
        run('image','rm',tag)
        before=observe()
        if before['status']!='PASS' or before['images']!=original['images']:
            raise ValueError('fixture not absent')
        with archive.open('rb') as stream:
            run('image','load',input=stream.read())
        after=observe()
        if after['status']!='PASS' or compare(before['images'],after['images'],candidate=image)['status']!='PASS':
            raise ValueError('protected images changed')
        loaded=json.loads(run('image','inspect',image))[0]
        if loaded['Id']!=image or loaded.get('RepoTags'):
            raise ValueError('loaded identity mismatch')
        print(json.dumps(dict(status='PASS',scope='hosted_synthetic_image_roundtrip',
            synthetic_image_loaded=True,historical_images_preserved=True,
            operational_permit=False,production_authorized=False,activation_executed=False)))

if __name__=='__main__':
    main()
