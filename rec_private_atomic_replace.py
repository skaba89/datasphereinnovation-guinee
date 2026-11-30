"""Private file CAS primitive; caller holds exclusive cooperative lock.
Not a deployment entry point. Only the two REC metadata filenames are allowed.
"""
import os
import secrets
from rec_registry_reader import checked_dir,read_private,sha,LIMIT

def replace(fd,name,raw,*,expected_sha256,owner):
    if name not in ('active.json','compose.rec.approved.json'):
        raise ValueError('unsupported filename')
    if type(raw) is not bytes or not 0<len(raw)<=LIMIT:
        raise ValueError('invalid replacement bytes')
    checked_dir(fd,owner)
    previous=read_private(fd,name,owner)
    if sha(previous)!=expected_sha256:
        raise ValueError('stale bytes')
    temp='.rec-cas-'+secrets.token_hex(16)
    child=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
    try:
        with os.fdopen(child,'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        if read_private(fd,name,owner)!=previous:
            raise ValueError('concurrent change')
        os.replace(temp,name,src_dir_fd=fd,dst_dir_fd=fd)
        os.fsync(fd)
        if read_private(fd,name,owner)!=raw:
            raise ValueError('replacement mismatch')
        return sha(raw)
    finally:
        try:
            os.unlink(temp,dir_fd=fd)
        except FileNotFoundError:
            pass
