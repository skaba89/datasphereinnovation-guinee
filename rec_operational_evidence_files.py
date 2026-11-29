"""Verify byte digests of explicitly selected private evidence files.
This is integrity verification, not proof of independent runtime observation.
"""
import os
import re
from pathlib import Path
from rec_registry_reader import checked_dir,read_private,sha

NAMES=('qualification-consolidated.json','ci-proof.json','image-verification.json')
def review(directory,*,expected,owner=0):
    result=dict(status='BLOCKED',scope='private_evidence_bytes',operational_permit=False,
                production_authorized=False,activation_executed=False,live_state_verified=False)
    try:
        if type(expected) is not dict or set(expected)!=set(NAMES):
            return result
        if any(type(v) is not str or not re.fullmatch(r'[0-9a-f]{64}',v) for v in expected.values()):
            return result
        fd=os.open(Path(directory),os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            checked_dir(fd,owner)
            first={n:sha(read_private(fd,n,owner)) for n in NAMES}
            second={n:sha(read_private(fd,n,owner)) for n in NAMES}
            if first==second==expected:
                result.update(status='PASS',file_count=len(NAMES),byte_integrity_verified=True)
        finally:
            os.close(fd)
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
