"""Read-only source observations under cooperative lock held by caller."""
import subprocess
from rec_transaction_journal import validate,digest
from rec_backup_journal_gate import generation
from rec_live_preflight import command,preflight
from rec_protected_inventory_journal import capture
from rec_dynamic_alert_policy import RUNTIME

def collect(registry,journal,*,expected_head,canonical_raw,invoke=command):
    result=dict(status='BLOCKED',scope='operational_source_measurement',operational_permit=False,
                activation_executed=False,production_authorized=False)
    try:
        record=journal.read()
        if validate(record)!='AUTHORIZED' or record['head']!=expected_head:
            return result
        pointer,pointer_raw=registry.active()
        if pointer['active_release']!=record['source']:
            return result
        source,raw=registry.release(record['source'])
        before=generation(source,invoke)
        report=preflight(source,raw,canonical_raw,invoke=invoke)
        if report['status']!='PASS' or set(report['checks'])!=RUNTIME or not all(v is True for v in report['checks'].values()):
            return result
        baseline=capture(record,source,invoke=invoke)
        if ((baseline['source_container_id'],baseline['source_started_at'])!=before
            or generation(source,invoke)!=before or journal.read()!=record
            or registry.active()!=(pointer,pointer_raw) or registry.release(record['source'])!=(source,raw)):
            return result
        result.update(status='PASS',transaction_id=record['transaction_id'],journal_head=expected_head,
                      source_container_id=before[0],source_generation_sha256=digest(list(before)),
                      protected_inventory_sha256=digest(baseline),runtime_report_sha256=digest(report))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
