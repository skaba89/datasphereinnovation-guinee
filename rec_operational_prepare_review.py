"""Prepare a journal contract from independently reviewed bindings.
Pure computation. No nonce consumption, installed state writes or deployment permit.
"""
from rec_operational_journal_contract import prepare
from rec_operational_evidence_contract import review as bindings_review
from rec_transaction_journal import digest

def review(bindings,signature_review,*,expected):
    result=dict(status='BLOCKED',scope='operational_prepare_review',
                operational_permit=False,production_authorized=False,activation_executed=False)
    try:
        if bindings_review(bindings,expected=expected)['status']!='PASS':
            return result
        if (signature_review['status']!='PASS'
            or signature_review['scope']!='caller_locked_operational_signature_review'
            or signature_review['transaction_id']!=bindings['transaction_id']
            or signature_review['journal_head']!=bindings['journal_head']
            or signature_review['bindings_sha256']!=digest(bindings)
            or any(signature_review[k] is not False for k in
                   ('operational_permit','production_authorized','activation_executed','nonce_consumed'))):
            return result
        record=prepare(transaction_id=bindings['transaction_id'],source=bindings['source'],
                       target=bindings['target'],rehearsal_head=bindings['journal_head'],
                       evidence_sha256=digest(bindings))
        result.update(status='PASS',record=record,independent_restore_required=True)
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
