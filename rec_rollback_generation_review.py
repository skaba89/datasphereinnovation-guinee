"""Read-only rollback evidence binding, not a rollback executor."""
from rec_operational_journal_contract import validate
from rec_operational_rollback_contract import review as contract
from rec_backup_journal_gate import generation
from rec_transaction_journal import digest
from rec_live_preflight import command
import subprocess

def review(record,source,target,evidence,*,expected,expected_head,invoke=command):
    result=dict(status='BLOCKED',scope='rollback_generation_review',
                operational_permit=False,rollback_executed=False,production_authorized=False,
                activation_executed=False,data_restore_authorized=False)
    try:
        if (validate(record)!='ROLLBACK_REQUIRED' or record['head']!=expected_head
            or source['release_id']!=record['source'] or target['release_id']!=record['target']
            or evidence['journal_head']!=expected_head or evidence['source']!=record['source']
            or evidence['target']!=record['target'] or evidence['source_image']!=source['image_id']
            or evidence['target_image']!=target['image_id']):
            return result
        before=generation(target,invoke)
        if digest(list(before))!=evidence['generation_sha256']:
            return result
        checked=contract(evidence,expected=expected)
        if checked['status']!='PASS' or generation(target,invoke)!=before:
            return result
        result.update(status='PASS',journal_head=expected_head,generation_sha256=digest(list(before)),
                      compatibility_independently_verified=False)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OSError,subprocess.SubprocessError):
        pass
    return result
