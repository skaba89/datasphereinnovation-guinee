"""Validate a business evidence document against independently trusted bindings.
This is a document check, not an authenticated signature or live business probe.
"""
import re
from rec_transaction_journal import digest

CHECKS=frozenset(('authentication','tenant_isolation','cms_read','crm_read','finance_reconciliation',
                  'documents_read','rbac_negative','audit_read'))
FIELDS={'environment','transaction_id','release_id','journal_head','generation_sha256','checks','production_authorized'}

def review(report,*,transaction_id,release_id,journal_head,generation_sha256,expected_sha256):
    result=dict(status='BLOCKED',scope='business_evidence_document',operational_permit=False,
                production_authorized=False,live_business_verified=False)
    try:
        if type(report) is not dict or set(report)!=FIELDS:
            return result
        if report['environment']!='REC' or report['production_authorized'] is not False:
            return result
        for key,value,pattern in (('transaction_id',transaction_id,r'[0-9a-f]{32}'),
            ('release_id',release_id,r'[0-9a-f]{40}'),('journal_head',journal_head,r'[0-9a-f]{64}'),
            ('generation_sha256',generation_sha256,r'[0-9a-f]{64}')):
            if not re.fullmatch(pattern,value) or report[key]!=value:
                return result
        checks=report['checks']
        if type(checks) is not dict or set(checks)!=CHECKS or not all(v is True for v in checks.values()):
            return result
        if digest(report)!=expected_sha256:
            return result
        result.update(status='PASS',evidence_sha256=expected_sha256,check_count=len(CHECKS),
                      independent_provenance_required=True)
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
