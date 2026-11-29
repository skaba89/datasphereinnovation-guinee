"""Validate a proposed binding set; does not independently observe evidence."""
import re
from prod_authorization import canonical
from rec_operational_approval import PATTERNS
import hashlib

def review(bindings,*,expected):
    result=dict(status='BLOCKED',scope='operational_evidence_contract_only',
                operational_permit=False,activation_executed=False,production_authorized=False,
                evidence_independently_verified=False)
    try:
        if type(bindings) is not dict or type(expected) is not dict:
            return result
        if set(bindings)!=set(PATTERNS) or set(expected)!=set(PATTERNS):
            return result
        if any(type(bindings[k]) is not str or not re.fullmatch(p,bindings[k]) for k,p in PATTERNS.items()):
            return result
        if bindings!=expected or bindings['source']==bindings['target']:
            return result
        result.update(status='PASS',bindings_sha256=hashlib.sha256(canonical(bindings)).hexdigest())
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
