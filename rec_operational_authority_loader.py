"""Read existing operator-provisioned public authority files; never create keys."""
import hashlib
import hmac
import os
import re
from pathlib import Path
from rec_registry_reader import checked_dir,read_private

def load(directory,*,trusted_operational_pin,trusted_rehearsal_pin,owner=0):
    if (not isinstance(trusted_operational_pin,str) or not re.fullmatch(r'[0-9a-f]{64}',trusted_operational_pin)
        or not isinstance(trusted_rehearsal_pin,str) or not re.fullmatch(r'[0-9a-f]{64}',trusted_rehearsal_pin)
        or trusted_operational_pin==trusted_rehearsal_pin):
        raise ValueError('distinct trusted authority pins required')
    p=Path(directory)
    if not p.is_absolute() or p.resolve()!=p:
        raise ValueError('invalid authority directory')
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        checked_dir(fd,owner)
        def read():
            return (read_private(fd,'rec-operational-public.raw',owner),
                    read_private(fd,'rec-operational-pin.sha256',owner),
                    read_private(fd,'rec-authority-public.raw',owner),
                    read_private(fd,'rec-authority-pin.sha256',owner))
        proof=read()
        public,pin,rehearsal,rpin=proof
        if (len(public)!=32 or len(rehearsal)!=32 or public==rehearsal
            or pin!=trusted_operational_pin.encode()+b'\n'
            or rpin!=trusted_rehearsal_pin.encode()+b'\n'
            or not hmac.compare_digest(hashlib.sha256(public).hexdigest(),trusted_operational_pin)
            or not hmac.compare_digest(hashlib.sha256(rehearsal).hexdigest(),trusted_rehearsal_pin)
            or read()!=proof):
            raise ValueError('authority mismatch')
        return public
    finally:
        os.close(fd)
