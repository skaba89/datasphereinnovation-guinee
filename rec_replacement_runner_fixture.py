"""Exercise the fixed replacement command with an injected fixture executor only.
No default subprocess executor and no operational authorization.
"""
from rec_transaction_journal import digest
import subprocess

COMMAND=('/usr/bin/docker','compose','--project-name','dsig-rec',
         '--project-directory','/etc/dsig-rec','--file','/etc/dsig-rec/compose.rec.approved.json',
         'up','--detach','--no-deps','--no-build','--pull','never','--force-recreate','dsig')

def exercise(plan,*,fixture_executor):
    result=dict(status='BLOCKED',scope='replacement_runner_fixture',operational_permit=False,
                production_authorized=False,activation_executed=False,manual_review_required=False)
    try:
        if (plan['status']!='PASS' or plan['scope']!='rec_replacement_plan_only'
            or any(plan[k] is not False for k in ('operational_permit','production_authorized','activation_executed'))
            or plan['preserve_volume'] is not True or plan['command_plan']!=list(COMMAND)
            or plan['command_plan_sha256']!=digest(list(COMMAND))):
            return result
        result['manual_review_required']=True
        fixture_executor(list(COMMAND))
        result.update(status='PASS',fixture_invoked=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError):
        pass
    return result
