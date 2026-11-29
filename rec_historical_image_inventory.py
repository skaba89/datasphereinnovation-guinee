"""Read-only image inventory; compare around a future candidate import."""
import re
import json
import subprocess
from rec_live_preflight import DOCKER,command
from rec_transaction_journal import digest
IMAGE=r'sha256:[0-9a-f]{64}'

def snapshot(*,invoke=command):
    def ids():
        rows=invoke([DOCKER,'image','ls','--all','--no-trunc','--quiet']).decode().splitlines()
        if any(not re.fullmatch(IMAGE,x) for x in rows):
            raise ValueError('invalid image id')
        return sorted(set(rows))
    before=ids()
    result={}
    for image in before:
        rows=json.loads(invoke([DOCKER,'image','inspect',image]))
        if type(rows) is not list or len(rows)!=1 or rows[0]['Id']!=image:
            raise ValueError('invalid image inspection')
        obj=rows[0]
        # Hash entire metadata without returning environment or label values.
        result[image]=digest(obj)
    if ids()!=before:
        raise ValueError('image inventory changed')
    return result

def observe(*,invoke=command):
    try:
        first=snapshot(invoke=invoke)
        if first!=snapshot(invoke=invoke):
            raise ValueError('unstable inventory')
        return dict(status='PASS',images=first,operational_permit=False)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError):
        return dict(status='BLOCKED',operational_permit=False)

def compare(before,after,*,candidate):
    result=dict(status='BLOCKED',scope='historical_image_comparison',
                image_loaded=False,operational_permit=False,
                production_authorized=False,activation_executed=False)
    try:
        if not re.fullmatch(IMAGE,candidate) or candidate in before:
            return result
        if (set(after)==set(before)|{candidate}
            and all(re.fullmatch(IMAGE,k) and re.fullmatch(r'[0-9a-f]{64}',v)
                    for k,v in after.items())
            and all(after[k]==v for k,v in before.items())):
            result['status']='PASS'
    except (TypeError,ValueError,AttributeError,KeyError):
        pass
    return result
