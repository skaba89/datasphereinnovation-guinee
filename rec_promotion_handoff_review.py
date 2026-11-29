"""Read-only promotion handoff. Never writes the installed registry.
The caller must re-collect evidence before any future operational action.
"""
import re
from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry
from rec_transaction_journal import Journal,validate,digest
from rec_active_pointer_transition_plan import review as pointer_plan

def review(*,registry,lock,journal,expected_head,expected_pointer_sha256,post_report,owner=0):
    result=dict(status='BLOCKED',scope='promotion_handoff_review',operational_permit=False,
                production_authorized=False,registry_modified=False,activation_executed=False,
                lock_retained=False,independent_data_integrity_verified=False)
    try:
        with exclusive_lock(lock,owner), Registry(registry,owner=owner) as store, Journal(journal,owner) as log:
            record=log.read()
            if (validate(record)!='VERIFYING' or record['head']!=expected_head
                or post_report['scope']!='locked_postactivation_review'
                or post_report['status']!='PASS'
                or post_report['transaction_id']!=record['transaction_id']
                or post_report['journal_head']!=expected_head
                or any(post_report[k] is not False for k in ('operational_permit','production_authorized','activation_executed','lock_retained','volume_data_integrity_verified'))
                or not re.fullmatch(r'[0-9a-f]{64}',post_report['evidence_sha256'])):
                return result
            plan=pointer_plan(store,record,expected_head=expected_head,
                expected_pointer_sha256=expected_pointer_sha256,post_report=post_report)
            if plan['status']!='PASS' or log.read()!=record:
                return result
            result.update(status='PASS',journal_head=expected_head,
                          transaction_id=record['transaction_id'],
                          plan_sha256=digest(plan),proposed_pointer_sha256=plan['proposed_pointer_sha256'])
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
