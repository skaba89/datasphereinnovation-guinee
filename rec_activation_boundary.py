"""Persist activation boundary only, not a permit or runtime executor.
Trusted caller must hold deployment lock and independently qualify restore.
"""
from rec_operational_signature_freshness import review as freshness
from rec_operational_journal_contract import validate
from rec_protected_inventory_journal import review as inventory_review
from rec_transaction_journal import digest
from rec_live_preflight import command

def advance(storage,journal,source,ledger,envelope,public_key,*,approved_pin,rehearsal_pin,expected,expected_head,invoke=command):
    result=dict(status='BLOCKED',scope='activation_boundary_only',operational_permit=False,
                activation_executed=False,production_authorized=False,manual_review_required=False)
    try:
        r=storage.read()
        j=journal.read()
        if (validate(r)!='AUTHORIZED' or r['head']!=expected_head
            or j['head']!=r['rehearsal_head'] or source['release_id']!=r['source']
            or any(j[k]!=r[k] or r[k]!=expected[k] for k in ('transaction_id','source','target'))
            or r['events'][0]['evidence_sha256']!=digest(expected)):
            return result
        args=dict(approved_pin=approved_pin,rehearsal_pin=rehearsal_pin,expected=expected,expected_head=expected_head)
        if freshness(storage,ledger,envelope,public_key,**args)['status']!='PASS':
            return result
        proof=inventory_review(journal,expected_head=j['head'],expected_baseline_sha256=expected['protected_inventory_sha256'],source=source,invoke=invoke)
        if proof['status']!='PASS' or storage.read()!=r or journal.read()!=j:
            return result
        if freshness(storage,ledger,envelope,public_key,**args)['status']!='PASS':
            return result
        result['manual_review_required']=True
        updated=storage.advance(transaction_id=r['transaction_id'],expected_head=expected_head,
            state='ACTIVATING',evidence_sha256=expected['protected_inventory_sha256'])
        if validate(updated)!='ACTIVATING':
            return result
        result.update(status='PASS',journal_head=updated['head'],independent_activation_authorization_required=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
