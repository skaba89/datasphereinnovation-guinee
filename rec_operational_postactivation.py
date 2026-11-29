"""Read-only target runtime measurement; not permission to commit or activate."""
import subprocess
from rec_operational_journal_contract import validate
from rec_backup_journal_gate import generation
from rec_live_preflight import command,preflight
from rec_dynamic_alert_policy import RUNTIME
from rec_transaction_journal import digest

def collect(record,manifest,raw,canonical_raw,*,expected_head,invoke=command):
    result=dict(status='BLOCKED',scope='operational_target_runtime_observation',
                operational_permit=False,activation_executed=False,production_authorized=False)
    try:
        if (validate(record)!='VERIFYING' or record['head']!=expected_head
                or manifest['release_id']!=record['target']):
            return result
        before=generation(manifest,invoke)
        report=preflight(manifest,raw,canonical_raw,invoke=invoke)
        after=generation(manifest,invoke)
        if (before!=after or report['status']!='PASS' or set(report['checks'])!=RUNTIME
                or not all(v is True for v in report['checks'].values())):
            return result
        result.update(status='PASS',transaction_id=record['transaction_id'],
                      journal_head=expected_head,container_id=after[0],
                      target_generation_sha256=digest(list(after)),image_id=manifest['image_id'],
                      runtime_report_sha256=digest(report))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
