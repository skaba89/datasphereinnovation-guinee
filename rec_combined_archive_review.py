"""Read-only combined archive review, on the same open file descriptor.
No Docker load. The expected digest must come from authenticated distribution metadata.
"""
import os
import stat
import hashlib
from rec_registry_reader import checked_dir,read_private,decode
from rec_image_archive_preload import check_manifest,identity
from rec_docker_tar_policy import inspect
from rec_transaction_journal import digest

def review(directory,ci,*,expected_archive_sha256,owner=0):
    result=dict(status='BLOCKED',scope='combined_archive_review',image_loaded=False,
                operational_permit=False,production_authorized=False,activation_executed=False)
    fd=None
    try:
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        checked_dir(fd,owner)
        if set(os.listdir(fd))!={'manifest.json','image.tar.gz'}:
            return result
        raw=read_private(fd,'manifest.json',owner)
        m=decode(raw)
        check_manifest(m,ci)
        if m['archive_sha256']!=expected_archive_sha256:
            return result
        child=os.open('image.tar.gz',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(child,'rb') as stream:
            info=os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=owner or info.st_nlink!=1
                or stat.S_IMODE(info.st_mode)!=0o600 or info.st_size!=m['archive_size']):
                return result
            def hash_file():
                stream.seek(0)
                h=hashlib.sha256()
                total=0
                for chunk in iter(lambda:stream.read(1024*1024),b''):
                    total+=len(chunk)
                    if total>m['archive_size']:
                        raise ValueError('archive changed')
                    h.update(chunk)
                return total==m['archive_size'] and h.hexdigest()==expected_archive_sha256
            if not hash_file():
                return result
            stream.seek(0)
            policy=inspect(stream,image_id=m['image_id'],commit=m['git_commit'],
                           uncompressed_size=m['uncompressed_size'])
            if policy['status']!='PASS' or policy.get('layer_content_verified') is not True:
                return result
            if (not hash_file() or identity(info)!=identity(os.fstat(stream.fileno()))
                or identity(info)!=identity(os.stat('image.tar.gz',dir_fd=fd,follow_symlinks=False))
                or read_private(fd,'manifest.json',owner)!=raw or set(os.listdir(fd))!={'manifest.json','image.tar.gz'}):
                return result
            result.update(status='PASS',archive_sha256=expected_archive_sha256,
                          image_id=m['image_id'],git_commit=m['git_commit'],policy_sha256=digest(policy),
                          provenance_authenticated=False)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError):
        pass
    finally:
        if fd is not None:
            os.close(fd)
    return result
