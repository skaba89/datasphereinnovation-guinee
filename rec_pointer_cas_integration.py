"""Low-level pointer persistence only; no journal commit or deployment permit.
Caller retains lock and independently verifies fresh business and runtime evidence.
"""
from rec_private_atomic_replace import replace
from rec_operational_journal_contract import validate
from rec_transaction_journal import canonical,digest
from rec_registry_reader import sha

def install(storage,registry,postcheck,*,expected_head,expected_pointer_sha256,expected_convergence_sha256):
    result=dict(status='BLOCKED',scope='pointer_persistence_only',operational_permit=False,
                production_authorized=False,activation_executed=False,manual_review_required=False)
    try:
        r=storage.read()
        if validate(r)!='VERIFYING' or r['head']!=expected_head:
            return result
        if (postcheck['status']!='PASS' or postcheck['scope']!='integrated_operational_postcheck'
            or postcheck['journal_head']!=expected_head or postcheck['convergence_sha256']!=expected_convergence_sha256
            or any(postcheck[k] is not False for k in ('operational_permit','production_authorized','activation_executed','commit_authorized'))):
            return result
        plan=postcheck['pointer_plan']
        new=dict(schema_version=1,environment='REC',active_release=r['target'],previous_release=r['source'],production_authorized=False)
        pointer,raw=registry.active()
        if (pointer['active_release']!=r['source'] or sha(raw)!=expected_pointer_sha256
            or plan['expected_pointer_sha256']!=expected_pointer_sha256 or plan['proposed_pointer']!=new
            or plan['proposed_pointer_sha256']!=digest(new) or plan['journal_head']!=expected_head):
            return result
        if storage.read()!=r or registry.active()!=(pointer,raw):
            return result
        result['manual_review_required']=True
        actual=replace(registry.fd,'active.json',canonical(new),expected_sha256=expected_pointer_sha256,owner=registry.owner)
        if registry.active()[0]!=new or storage.read()!=r:
            return result
        result.update(status='PASS',pointer_sha256=actual,manual_review_required=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
