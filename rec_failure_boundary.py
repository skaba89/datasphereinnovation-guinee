"""Record an explicit manual recovery decision under caller-held global lock.
No automatic rollback, retry or operational permission.
"""
import re
from rec_operational_journal_contract import validate
from rec_transaction_journal import digest

REASONS={'replacement_timeout','runtime_failed','readiness_failed','protected_inventory_changed',
         'business_validation_failed','pointer_ambiguous','configuration_ambiguous'}

def record_failure(storage,*,expected_head,reason,observation_sha256,rollback_review_requested=False):
    result=dict(status='BLOCKED',scope='failure_boundary_only',operational_permit=False,
                production_authorized=False,rollback_executed=False,automatic_retry=False)
    try:
        r=storage.read()
        if (validate(r) not in ('ACTIVATING','VERIFYING') or r['head']!=expected_head
            or reason not in REASONS or not re.fullmatch(r'[0-9a-f]{64}',observation_sha256)
            or type(rollback_review_requested) is not bool):
            return result
        state='ROLLBACK_REQUIRED' if rollback_review_requested and reason not in ('pointer_ambiguous','configuration_ambiguous','protected_inventory_changed') else 'MANUAL_REQUIRED'
        evidence=digest(dict(reason=reason,observation_sha256=observation_sha256,head=expected_head))
        if storage.read()!=r:
            return result
        updated=storage.advance(transaction_id=r['transaction_id'],expected_head=expected_head,state=state,evidence_sha256=evidence)
        if validate(updated)==state:
            result.update(status='PASS',state=state,journal_head=updated['head'])
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
