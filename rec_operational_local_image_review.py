"""Read-only local Docker image verification, no pull or container mutation."""
import json
import re
import subprocess
from rec_live_preflight import DOCKER,command

def review(manifest,*,invoke=command):
    result=dict(status='BLOCKED',scope='operational_local_image_review',operational_permit=False,
                activation_executed=False,production_authorized=False)
    try:
        image=manifest['image_id']
        ref=manifest['image_reference']
        revision=manifest['git_commit']
        if (manifest['environment']!='REC' or manifest['production_authorized'] is not False
            or not re.fullmatch(r'sha256:[0-9a-f]{64}',image)
            or not re.fullmatch(r'[0-9a-f]{40}',revision) or not isinstance(ref,str)
            or not ref or ref.startswith('-') or any(c.isspace() for c in ref)):
            return result
        def inspect(value):
            rows=json.loads(invoke([DOCKER,'image','inspect',value]))
            if type(rows) is not list or len(rows)!=1:
                raise ValueError('image identity')
            return rows[0]
        first=inspect(ref)
        second=inspect(image)
        if (first['Id']!=image or second['Id']!=image
            or any(x['Config']['Labels']['org.opencontainers.image.revision']!=revision for x in (first,second))
            or inspect(ref)!=first):
            return result
        result.update(status='PASS',image_id=image,git_commit=revision)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
