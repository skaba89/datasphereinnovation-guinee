"""Read-only pointer plan; never updates the installed registry."""
from rec_operational_journal_contract import validate
from rec_registry_reader import sha
from rec_transaction_journal import digest
import re

def review(registry,record,*,expected_head,expected_pointer_sha256,post_report):
    result=dict(status='BLOCKED',scope='operational_pointer_plan_only',registry_modified=False,
                operational_permit=False,activation_executed=False,production_authorized=False)
    try:
        if validate(record)!='VERIFYING' or record['head']!=expected_head:
            return result
        pointer,raw=registry.active()
        if sha(raw)!=expected_pointer_sha256 or pointer['active_release']!=record['source']:
            return result
        source=registry.release(record['source'])
        target=registry.release(record['target'])
        if (source[0]['image_id']==target[0]['image_id']
            or post_report['status']!='PASS' or post_report['scope']!='operational_target_runtime_observation'
            or post_report['transaction_id']!=record['transaction_id'] or post_report['journal_head']!=expected_head
            or post_report['image_id']!=target[0]['image_id']
            or any(post_report[k] is not False for k in ('operational_permit','activation_executed','production_authorized'))
            or any(not re.fullmatch(r'[0-9a-f]{64}',post_report[k]) for k in ('container_id','target_generation_sha256','runtime_report_sha256'))):
            return result
        if registry.active()!=(pointer,raw) or registry.release(record['source'])!=source or registry.release(record['target'])!=target:
            return result
        proposed=dict(schema_version=1,environment='REC',active_release=record['target'],
                      previous_release=record['source'],production_authorized=False)
        result.update(status='PASS',proposed_pointer=proposed,proposed_pointer_sha256=digest(proposed),
                      expected_pointer_sha256=sha(raw),post_report_sha256=digest(post_report),journal_head=expected_head)
    except (ValueError,OSError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
