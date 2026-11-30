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


FILES=dict(rehearsal=('rec-authority-public.raw','rec-authority-pin.sha256'),
           operational=('rec-operational-public.raw','rec-operational-pin.sha256'),
           business=('rec-business-public.raw','rec-business-pin.sha256'))


def load_all(directory,*,trusted_business_pin,trusted_operational_pin,trusted_rehearsal_pin,owner=0):
    """Return the three raw public keys by role; pins must be pairwise distinct."""
    pins=dict(rehearsal=trusted_rehearsal_pin,operational=trusted_operational_pin,
              business=trusted_business_pin)
    if (any(not isinstance(p,str) or not re.fullmatch(r'[0-9a-f]{64}',p) for p in pins.values())
            or len(set(pins.values()))!=3):
        raise ValueError('distinct trusted authority pins required')
    operational=load(directory,trusted_operational_pin=trusted_operational_pin,
                     trusted_rehearsal_pin=trusted_rehearsal_pin,owner=owner)
    fd=os.open(Path(directory),os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        checked_dir(fd,owner)
        def read():
            return {role:tuple(read_private(fd,name,owner) for name in names) for role,names in FILES.items()}
        proof=read()
        for role,(public,pin) in proof.items():
            if (len(public)!=32 or pin!=pins[role].encode()+b'\n'
                    or not hmac.compare_digest(hashlib.sha256(public).hexdigest(),pins[role])):
                raise ValueError('authority mismatch')
        if proof['operational'][0]!=operational or read()!=proof:
            raise ValueError('authority mismatch')
        return {role:public for role,(public,_) in proof.items()}
    finally:
        os.close(fd)
