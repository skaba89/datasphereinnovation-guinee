"""Capture and persist the rehearsal-bound inventory under the caller's global lock.
No activation or journal transition. Existing sidecars are never overwritten.
"""
from rec_transaction_journal import validate,digest
from rec_protected_inventory_journal import capture,persist,review
from rec_operational_journal_contract import validate as validate_operational
from rec_live_preflight import command
import subprocess

def record(journal,storage,source,bindings,*,expected_head,invoke=command):
    result=dict(status='BLOCKED',scope='operational_baseline_persistence',
                operational_permit=False,production_authorized=False,activation_executed=False,
                manual_review_required=False)
    try:
        rehearsal=journal.read()
        operational=storage.read()
        if (validate(rehearsal)!='AUTHORIZED' or validate_operational(operational)!='AUTHORIZED'
            or operational['head']!=expected_head or rehearsal['head']!=operational['rehearsal_head']
            or any(rehearsal[k]!=operational[k] or rehearsal[k]!=bindings[k] for k in ('transaction_id','source','target'))
            or bindings['journal_head']!=rehearsal['head']
            or operational['events'][0]['evidence_sha256']!=digest(bindings)):
            return result
        baseline=capture(rehearsal,source,invoke=invoke)
        if (digest(baseline)!=bindings['protected_inventory_sha256']
            or baseline['source_container_id']!=bindings['source_container_id']
            or digest([baseline['source_container_id'],baseline['source_started_at']])!=bindings['source_generation_sha256']
            or storage.read()!=operational or journal.read()!=rehearsal):
            return result
        result['manual_review_required']=True
        saved=persist(journal,rehearsal,baseline)
        checked=review(journal,expected_head=rehearsal['head'],
            expected_baseline_sha256=bindings['protected_inventory_sha256'],source=source,invoke=invoke)
        if (saved['status']!='PASS' or checked['status']!='PASS' or storage.read()!=operational):
            return result
        result.update(status='PASS',manual_review_required=False,journal_head=expected_head,
                      baseline_sha256=digest(baseline))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
