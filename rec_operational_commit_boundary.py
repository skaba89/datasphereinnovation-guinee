"""Low-level journal closure; trusted caller must independently authorize commit.
No runtime mutations, no automatic recovery, no proof of live business integrity.
"""
from rec_operational_journal_contract import validate
from rec_registry_reader import sha
from rec_transaction_journal import digest
import re

def close(storage,registry,postcheck,persisted,*,expected_head,expected_business_sha256):
    result=dict(status='BLOCKED',scope='commit_boundary_only',operational_permit=False,
                production_authorized=False,activation_executed=False,manual_review_required=True)
    try:
        r=storage.read()
        if validate(r)!='VERIFYING' or r['head']!=expected_head:
            return result
        if (postcheck['status']!='PASS' or postcheck['scope']!='integrated_operational_postcheck'
            or postcheck['journal_head']!=expected_head or postcheck['commit_authorized'] is not False
            or persisted['status']!='PASS' or persisted['scope']!='pointer_persistence_only'
            or not re.fullmatch(r'[0-9a-f]{64}',expected_business_sha256)):
            return result
        if any(x[k] is not False for x in (postcheck,persisted) for k in ('operational_permit','production_authorized','activation_executed')):
            return result
        pointer,raw=registry.active()
        if (pointer!=postcheck['pointer_plan']['proposed_pointer'] or pointer['active_release']!=r['target']
            or pointer['previous_release']!=r['source'] or sha(raw)!=persisted['pointer_sha256']):
            return result
        evidence=digest(dict(postcheck=postcheck,pointer=persisted,business_sha256=expected_business_sha256))
        if storage.read()!=r or registry.active()!=(pointer,raw):
            return result
        updated=storage.advance(transaction_id=r['transaction_id'],expected_head=expected_head,state='COMMITTED',evidence_sha256=evidence)
        if validate(updated)!='COMMITTED' or registry.active()!=(pointer,raw):
            return result
        result.update(status='PASS',journal_head=updated['head'],evidence_sha256=evidence,
                      business_digest_externally_supplied=True,manual_review_required=False)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
