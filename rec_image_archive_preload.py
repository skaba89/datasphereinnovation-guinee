"""Read-only validation of a candidate Docker export before any image load.

Validate the exact compressed bytes against the manifest and trusted CI review.
Never extract or load an archive. A future loader must preserve the verified
file identity across validation and loading and verify layer contents.
"""
import gzip
import hashlib
import os
import re
import stat

from rec_registry_reader import decode,checked_dir,read_private
from rec_transaction_journal import digest

LIMIT=1024*1024*1024
FIELDS={'schema_version','scope','git_commit','image_id','run_id','run_attempt',
        'architecture','archive_file','archive_size','archive_sha256','report_sha256',
        'uncompressed_size','workflow_success_verified','operational_permit',
        'production_authorized','activation_executed'}
FLAGS=dict(operational_permit=False,production_authorized=False,activation_executed=False,
           image_loaded=False,provenance_authenticated=False,layer_content_verified=False)


def check_manifest(m,ci):
    if (set(m)!=FIELDS or type(m['schema_version']) is not int or m['schema_version']!=1
        or m['scope']!='ci_qualified_image_candidate' or m['architecture']!='linux/amd64'
        or m['archive_file']!='image.tar.gz'
        or not re.fullmatch(r'[0-9a-f]{40}',m['git_commit'])
        or not re.fullmatch(r'sha256:[0-9a-f]{64}',m['image_id'])
        or not re.fullmatch(r'[0-9a-f]{64}',m['archive_sha256'])
        or not re.fullmatch(r'[0-9a-f]{64}',m['report_sha256'])
        or any(type(m[k]) is not int or not 0<m[k]<=LIMIT for k in ('archive_size','uncompressed_size'))
        or any(m[k] is not False for k in ('workflow_success_verified','operational_permit',
                                          'production_authorized','activation_executed'))):
        raise ValueError('manifest rejected')
    if (ci['status']!='PASS' or ci['scope']!='ci_evidence_chain_review'
        or ci['metadata_authenticated'] is not True or ci['artifact_bytes_verified'] is not True
        or ci['checks']!=dict(metadata=True,archive=True,stable_evidence=True)
        or any(v is not True for v in ci['checks'].values())
        or type(ci['run_id']) is not int or ci['run_id']<=0
        or type(ci['run_attempt']) is not int or ci['run_attempt']<=0
        or m['run_id']!=str(ci['run_id']) or m['run_attempt']!=str(ci['run_attempt'])
        or m['git_commit']!=ci['git_commit'] or m['image_id']!=ci['ci_image_id']
        or m['report_sha256']!=ci['report_sha256']):
        raise ValueError('CI identity rejected')


def identity(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def verify(directory,ci,*,owner=0):
    checks=dict(manifest=False,compressed_integrity=False,uncompressed_size=False,
                stable_file=False)
    result=dict(status='BLOCKED',scope='rec_image_archive_preload_review',checks=checks,**FLAGS)
    fd=None
    try:
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        checked_dir(fd,owner)
        if set(os.listdir(fd))!={'manifest.json','image.tar.gz'}:
            raise ValueError('unexpected files')
        raw=read_private(fd,'manifest.json',owner)
        m=decode(raw)
        check_manifest(m,ci)
        checks['manifest']=True
        child=os.open('image.tar.gz',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(child,'rb') as stream:
            info=os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=owner
                or stat.S_IMODE(info.st_mode)!=0o600 or info.st_nlink!=1
                or info.st_size!=m['archive_size']):
                raise ValueError('unsafe image archive')
            sha=hashlib.sha256()
            total=0
            for chunk in iter(lambda:stream.read(1024*1024),b''):
                total+=len(chunk)
                if total>m['archive_size']:
                    raise ValueError('compressed limit')
                sha.update(chunk)
            checks['compressed_integrity']=(total==m['archive_size'] and sha.hexdigest()==m['archive_sha256'])
            if not checks['compressed_integrity']:
                return result
            stream.seek(0)
            count=0
            with gzip.GzipFile(fileobj=stream,mode='rb') as gz:
                for chunk in iter(lambda:gz.read(1024*1024),b''):
                    count+=len(chunk)
                    if count>m['uncompressed_size']:
                        raise ValueError('decompression limit')
            checks['uncompressed_size']=count==m['uncompressed_size']
            checks['stable_file']=(identity(info)==identity(os.fstat(stream.fileno()))
                ==identity(os.stat('image.tar.gz',dir_fd=fd,follow_symlinks=False))
                and read_private(fd,'manifest.json',owner)==raw
                and set(os.listdir(fd))=={'manifest.json','image.tar.gz'})
        if all(checks.values()):
            result.update(status='PASS',git_commit=m['git_commit'],image_id=m['image_id'],
                          archive_sha256=m['archive_sha256'],manifest_sha256=digest(m))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError,OverflowError):
        pass
    finally:
        if fd is not None:
            os.close(fd)
    return result
