"""Read-only fresh signature and consumed ledger binding during ACTIVATING.
No deployment permit or runtime mutation.
"""
from rec_operational_approval import verify
from rec_operational_ledger_observation import review as observe
from rec_operational_journal_contract import validate
from rec_transaction_journal import digest

def review(storage,ledger,envelope,public_key,*,approved_pin,rehearsal_pin,expected,expected_head):
    result=dict(status='BLOCKED',scope='activation_consumption_binding',operational_permit=False,production_authorized=False,activation_executed=False)
    try:
        r=storage.read()
        if (validate(r)!='ACTIVATING' or r['head']!=expected_head
            or any(r[k]!=expected[k] for k in ('transaction_id','source','target'))
            or r['rehearsal_head']!=expected['journal_head']
            or r['events'][0]['evidence_sha256']!=digest(expected)
            or r['events'][-1]['evidence_sha256']!=expected['protected_inventory_sha256']):
            return result
        args=dict(approved_pin=approved_pin,rehearsal_pin=rehearsal_pin,expected=expected)
        if verify(envelope,public_key,**args)['status']!='PASS':
            return result
        proof=observe(ledger,envelope,public_key,**args)
        if proof['status']!='PASS' or digest(proof)!=r['events'][1]['evidence_sha256']:
            return result
        if storage.read()!=r or observe(ledger,envelope,public_key,**args)!=proof or verify(envelope,public_key,**args)['status']!='PASS':
            return result
        result.update(status='PASS',journal_head=expected_head,consumption_sha256=digest(proof))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
