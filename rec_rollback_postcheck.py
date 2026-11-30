"""Read-only observation after image-only rollback; never restore data."""
import subprocess
from rec_operational_journal_contract import validate
from rec_backup_journal_gate import generation
from rec_live_preflight import command,preflight
from rec_protected_service_inventory import observe as containers,compare as compare_containers
from rec_protected_docker_resources import observe as resources,compare as compare_resources
from rec_transaction_journal import digest

def review(record,source,raw,canonical_raw,baseline,*,expected_head,expected_baseline_sha256,invoke=command):
    result=dict(status='BLOCKED',scope='rollback_postcheck_only',operational_permit=False,
                production_authorized=False,rollback_executed=False,volume_data_integrity_verified=False)
    try:
        if (validate(record)!='ROLLBACK_REQUIRED' or record['head']!=expected_head
            or source['release_id']!=record['source'] or digest(baseline)!=expected_baseline_sha256
            or baseline['transaction_id']!=record['transaction_id']
            or baseline['authorized_head']!=record['rehearsal_head']
            or baseline['source']!=record['source'] or baseline['target']!=record['target']
            or next(e for e in record['events'] if e['state']=='ACTIVATING')['evidence_sha256']!=expected_baseline_sha256):
            return result
        before=generation(source,invoke)
        runtime=preflight(source,raw,canonical_raw,invoke=invoke)
        a,b=containers(before[0],invoke=invoke),resources(before[0],invoke=invoke)
        if any(x['status']!='PASS' for x in (runtime,a,b)):
            return result
        old=baseline['source_container_id']
        if (compare_containers(baseline['containers'],a['snapshot'],expected_old=old,expected_new=before[0])['status']!='PASS'
            or compare_resources(baseline['resources'],b['snapshot'],expected_old=old,expected_new=before[0])['status']!='PASS'
            or containers(before[0],invoke=invoke)!=a or resources(before[0],invoke=invoke)!=b
            or generation(source,invoke)!=before):
            return result
        result.update(status='PASS',journal_head=expected_head,source_generation_sha256=digest(list(before)),
                      observations_sha256=digest([runtime,a,b]),business_validation_required=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,StopIteration,subprocess.SubprocessError):
        pass
    return result
