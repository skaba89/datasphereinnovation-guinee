"""Observe actual Docker save format on hosted CI, without loading images.

This diagnostic does not approve the archive for import. It reports only
format properties, never image contents or environment variables.
"""
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rec_docker_tar_policy import inspect as validate_tar

LIMIT=1024*1024*1024
DOCKER='/usr/bin/docker'


def inspect_export(image,commit,*,validate=False):
    def local_identity():
        rows=json.loads(subprocess.check_output([DOCKER,'image','inspect',image],timeout=30))
        if type(rows) is not list or len(rows)!=1:
            raise ValueError('inspect cardinality')
        obj=rows[0]
        if obj['Id']!=image or obj['Config']['Labels']['org.opencontainers.image.revision']!=commit:
            raise ValueError('local image identity')
        return obj['Id']
    before=local_identity()
    with tempfile.TemporaryDirectory(prefix='dsig-ci-export-format-') as directory:
        path=Path(directory)/'image.tar'
        with path.open('xb') as output:
            subprocess.run([DOCKER,'image','save',image],stdout=output,
                           stderr=subprocess.DEVNULL,check=True,timeout=120)
        if not 0<path.stat().st_size<=LIMIT:
            raise ValueError('archive size rejected')
        with tarfile.open(path,'r:') as archive:
            members=archive.getmembers()
            if len(members)>256:
                raise ValueError('too many members')
            names=[m.name for m in members]
            if len(names)!=len(set(names)):
                raise ValueError('duplicate member')
            def metadata(name):
                m=archive.getmember(name)
                if not m.isfile() or not 0<m.size<=1024*1024:
                    raise ValueError('invalid metadata size')
                with archive.extractfile(m) as stream:
                    return json.load(stream)
            manifest=metadata('manifest.json')
            if type(manifest) is not list or len(manifest)!=1:
                raise ValueError('single image required')
            entry=manifest[0]
            cfg=archive.getmember(entry['Config'])
            if not cfg.isfile() or not 0<cfg.size<=1024*1024:
                raise ValueError('invalid config')
            with archive.extractfile(cfg) as stream:
                raw=stream.read()
            config_digest='sha256:'+hashlib.sha256(raw).hexdigest()
            # Containerd may expose an index/manifest digest as Id.
            # Observe differences without granting import permission.
            config_matches_image_id=config_digest==image
            config=json.loads(raw)
            if config['config']['Labels']['org.opencontainers.image.revision']!=commit:
                raise ValueError('revision mismatch')
            layers=entry['Layers']
            if not isinstance(layers,list) or not 0<len(layers)<=128:
                raise ValueError('invalid layers')
            compression=[]
            for name in layers:
                m=archive.getmember(name)
                if not m.isfile() or not 0<m.size<=LIMIT:
                    raise ValueError('invalid layer')
                with archive.extractfile(m) as stream:
                    prefix=stream.read(4)
                compression.append('gzip' if prefix.startswith(b'\x1f\x8b') else
                                   'zstd' if prefix==b'\x28\xb5\x2f\xfd' else 'other_or_raw')
            if local_identity()!=before:
                raise ValueError('local image changed')
            result=dict(status='PASS',scope='docker_save_format_observation',
                config_digest=config_digest,config_matches_image_id=config_matches_image_id,
                image_id=image,git_commit=commit,archive_size=path.stat().st_size,
                member_count=len(members),layer_count=len(layers),
                layer_compression=compression,has_oci_index='index.json' in names,
                has_oci_layout='oci-layout' in names,has_repository_tags=bool(entry.get('RepoTags')),
                has_layer_sources=bool(entry.get('LayerSources')),
                content_addressed_config=entry['Config']=='blobs/sha256/'+config_digest[7:],
                operational_permit=False,image_loaded=False,production_authorized=False,
                activation_executed=False)
        if validate:
            compressed=Path(directory)/'image.tar.gz'
            with path.open('rb') as source, gzip.open(compressed,'xb') as output:
                while chunk:=source.read(1024*1024):
                    output.write(chunk)
            with compressed.open('rb') as stream:
                policy=validate_tar(stream,image_id=image,commit=commit,
                                    uncompressed_size=path.stat().st_size)
            # Only fixed boolean checks and status, no raw metadata.
            result['tar_policy_status']=policy['status']
            result['tar_policy_checks']=policy['checks']
            result['layer_content_verified']=policy.get('layer_content_verified') is True
            # Diagnostic for the still unsupported OCI variants: no automatic
            # approval or import, and a separate strict gate must follow.
            result['import_ready']=False
        return result


def main():
    if (os.environ.get('GITHUB_ACTIONS')!='true'
        or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted'
        or os.environ.get('GITHUB_REPOSITORY')!='skaba89/datasphereinnovation-guinee'):
        raise ValueError('hosted DSIG CI only')
    args=sys.argv[1:]
    validate=len(args)==3 and args[2]=='--validate-tar'
    if len(args)!=2 and not validate:
        raise ValueError('invalid identity')
    image,commit=args[:2]
    if not re.fullmatch(r'sha256:[0-9a-f]{64}',image) or not re.fullmatch(r'[0-9a-f]{40}',commit):
        raise ValueError('invalid identity')
    if os.environ.get('GITHUB_SHA')!=commit:
        raise ValueError('checkout mismatch')
    print(json.dumps(inspect_export(image,commit,validate=validate),sort_keys=True))


if __name__=='__main__':
    try:
        main()
    except ValueError as exc:
        # Only explicitly authored error codes; never arbitrary exception text.
        allowed={'inspect cardinality','local image identity','archive size rejected',
            'too many members','duplicate member','invalid metadata size','single image required',
            'invalid config','revision mismatch','invalid layers','invalid layer',
            'local image changed','hosted DSIG CI only','invalid identity','checkout mismatch'}
        reason=str(exc) if str(exc) in allowed else 'invalid data'
        print('Docker export format observation blocked: '+reason,file=sys.stderr)
        raise SystemExit(1)
    except Exception as exc:
        print('Docker export format observation blocked: '+type(exc).__name__,file=sys.stderr)
        raise SystemExit(1)
