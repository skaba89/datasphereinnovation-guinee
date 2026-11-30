"""Read-only identification of a failed REC target. No rollback permit."""
import re
import subprocess
from rec_live_preflight import inspect,REC,command
from rec_transaction_journal import digest

def review(target,*,expected_container_id,invoke=command):
    result=dict(status='BLOCKED',scope='failed_target_identity_only',operational_permit=False,
                production_authorized=False,rollback_executed=False)
    try:
        if (target['environment']!='REC' or target['production_authorized'] is not False
            or not re.fullmatch(r'[0-9a-f]{64}',expected_container_id)):
            return result
        def measure():
            c=inspect(REC,invoke)
            labels=c['Config']['Labels']
            state=c['State']
            if (c['Id']!=expected_container_id or c['Image']!=target['image_id']
                or labels['org.opencontainers.image.revision']!=target['git_commit']
                or labels['com.docker.compose.project']!='dsig-rec'
                or labels['com.docker.compose.service']!='dsig'
                or state['Status'] not in ('running','exited','dead')
                or not state['StartedAt']):
                raise ValueError('identity')
            return [c['Id'],c['Image'],state['StartedAt'],state['Status']]
        first=measure()
        if measure()==first:
            result.update(status='PASS',identity_sha256=digest(first),runtime_status=first[-1])
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
