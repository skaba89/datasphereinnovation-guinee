"""Require current signature validity as well as durable consumption evidence.
Read-only, no replay or activation permit; caller holds cooperative lock.
"""
from rec_operational_approval import verify
from rec_operational_consumption_journal_audit import review as audit

def review(storage,ledger,envelope,public_key,*,approved_pin,rehearsal_pin,expected,expected_head):
    result=dict(status='BLOCKED',scope='operational_signature_freshness',operational_permit=False,
                activation_executed=False,production_authorized=False)
    try:
        args=dict(approved_pin=approved_pin,rehearsal_pin=rehearsal_pin,expected=expected)
        if verify(envelope,public_key,**args)['status']!='PASS':
            return result
        observed=audit(storage,ledger,envelope,public_key,expected_head=expected_head,**args)
        if observed['status']!='PASS' or verify(envelope,public_key,**args)['status']!='PASS':
            return result
        result.update(status='PASS',journal_head=expected_head,consumption_sha256=observed['consumption_sha256'])
    except (ValueError,TypeError,KeyError,AttributeError,OSError):
        pass
    return result
