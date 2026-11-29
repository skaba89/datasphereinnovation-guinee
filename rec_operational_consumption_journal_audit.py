"""Audit the consistency of a consumed signature and operational contract.
Read-only. A mismatch requires manual review; never resume or grant a permit.
Caller holds the global deployment lock and establishes expected bindings.
"""
from rec_operational_journal_contract import validate
from rec_operational_ledger_observation import review as observe
from rec_transaction_journal import digest

def review(storage,ledger,envelope,public_key,*,approved_pin,rehearsal_pin,expected,expected_head):
    result=dict(status='BLOCKED',action='MANUAL_REQUIRED',scope='operational_consumption_journal_audit',
                operational_permit=False,activation_executed=False,production_authorized=False,
                automatic_resume=False)
    try:
        record=storage.read()
        state=validate(record)
        if (record['head']!=expected_head or record['transaction_id']!=expected['transaction_id']
            or record['source']!=expected['source'] or record['target']!=expected['target']
            or record['rehearsal_head']!=expected['journal_head']
            or record['events'][0]['evidence_sha256']!=digest(expected)):
            return result
        args=dict(approved_pin=approved_pin,rehearsal_pin=rehearsal_pin,expected=expected)
        observed=observe(ledger,envelope,public_key,**args)
        if observed['status']!='PASS':
            return result
        if storage.read()!=record or observe(ledger,envelope,public_key,**args)!=observed:
            return result
        if state=='PREPARED':
            result['action']='REVIEW_CONSUMED_BEFORE_JOURNAL'
            return result
        if state!='AUTHORIZED' or record['events'][1]['evidence_sha256']!=digest(observed):
            return result
        result.update(status='PASS',action='AUDIT_ONLY',journal_head=expected_head,
                      consumption_sha256=digest(observed))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
