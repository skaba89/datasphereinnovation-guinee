"""Read-only postreplacement inventory review; no commit or deployment permit."""
import subprocess
from rec_operational_journal_contract import validate
from rec_transaction_journal import digest
from rec_protected_inventory_journal import FLAGS
from rec_protected_service_inventory import observe as containers,compare as compare_containers
from rec_protected_docker_resources import observe as resources,compare as compare_resources
from rec_backup_journal_gate import generation
from rec_live_preflight import command

def review(record,baseline,target,*,expected_baseline_sha256,expected_head,invoke=command):
    result=dict(status='BLOCKED',scope='operational_protected_postcheck',**FLAGS)
    try:
        if (validate(record)!='VERIFYING' or record['head']!=expected_head
            or target['release_id']!=record['target'] or digest(baseline)!=expected_baseline_sha256
            or baseline['source']!=record['source'] or baseline['target']!=record['target']
            or baseline['transaction_id']!=record['transaction_id']
            or baseline['authorized_head']!=record['rehearsal_head']
            or any(baseline[k] is not False for k in FLAGS)):
            return result
        event=next(e for e in record['events'] if e['state']=='ACTIVATING')
        if event['evidence_sha256']!=expected_baseline_sha256:
            return result
        before=generation(target,invoke)
        old=baseline['source_container_id']
        if old==before[0]:
            return result
        a=containers(before[0],invoke=invoke)
        b=resources(before[0],invoke=invoke)
        if a['status']!='PASS' or b['status']!='PASS':
            return result
        if (compare_containers(baseline['containers'],a['snapshot'],expected_old=old,expected_new=before[0])['status']!='PASS'
            or compare_resources(baseline['resources'],b['snapshot'],expected_old=old,expected_new=before[0])['status']!='PASS'
            or containers(before[0],invoke=invoke)!=a or resources(before[0],invoke=invoke)!=b
            or generation(target,invoke)!=before):
            return result
        result.update(status='PASS',journal_head=expected_head,baseline_sha256=expected_baseline_sha256,
            target_generation_sha256=digest(list(before)),observations_sha256=digest([a['snapshot'],b['snapshot']]))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,StopIteration,subprocess.SubprocessError):
        pass
    return result
