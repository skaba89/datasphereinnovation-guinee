"""Read-only convergence check of postactivation observations.
Caller must establish authentic fresh reports under the deployment lock.
No pointer write or commit authorization.
"""
import re
from rec_operational_journal_contract import validate
from rec_transaction_journal import digest

def review(record,runtime,protected,pointer,*,expected_head,expected_baseline_sha256):
    result=dict(status='BLOCKED',scope='operational_commit_review_only',
                operational_permit=False,production_authorized=False,activation_executed=False,
                registry_modified=False,commit_authorized=False)
    try:
        if validate(record)!='VERIFYING' or record['head']!=expected_head:
            return result
        reports=(runtime,protected,pointer)
        scopes=('operational_target_runtime_observation','operational_protected_postcheck','operational_pointer_plan_only')
        if any(r['status']!='PASS' or r['scope']!=s or r['journal_head']!=expected_head
            or any(r[k] is not False for k in ('operational_permit','production_authorized','activation_executed'))
            for r,s in zip(reports,scopes)):
            return result
        if (runtime['transaction_id']!=record['transaction_id']
            or runtime['target_generation_sha256']!=protected['target_generation_sha256']
            or protected['baseline_sha256']!=expected_baseline_sha256
            or next(e for e in record['events'] if e['state']=='ACTIVATING')['evidence_sha256']!=expected_baseline_sha256
            or pointer['post_report_sha256']!=digest(runtime)
            or pointer['registry_modified'] is not False):
            return result
        proposed=dict(schema_version=1,environment='REC',active_release=record['target'],
                      previous_release=record['source'],production_authorized=False)
        if pointer['proposed_pointer']!=proposed or pointer['proposed_pointer_sha256']!=digest(proposed):
            return result
        if any(not re.fullmatch(r'[0-9a-f]{64}',x) for x in (runtime['target_generation_sha256'],
            protected['observations_sha256'],expected_baseline_sha256,pointer['expected_pointer_sha256'])):
            return result
        result.update(status='PASS',journal_head=expected_head,convergence_sha256=digest(list(reports)),
                      fresh_independent_observations_required=True)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,StopIteration):
        pass
    return result
