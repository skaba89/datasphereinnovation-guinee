"""Low-level registry reconciliation after independently verified image-only rollback.
Caller holds global lock. No container or database mutation.
"""
import re
from rec_operational_journal_contract import validate
from rec_registry_reader import sha,decode
from rec_transaction_journal import canonical
from rec_private_atomic_replace import replace

def install(storage,registry,original_raw,postcheck,*,expected_head,expected_original_sha256,expected_current_sha256):
    result=dict(status='BLOCKED',scope='rollback_pointer_persistence',operational_permit=False,
                production_authorized=False,rollback_executed=False,manual_review_required=True)
    try:
        r=storage.read()
        if validate(r)!='ROLLBACK_REQUIRED' or r['head']!=expected_head:
            return result
        if (postcheck['status']!='PASS' or postcheck['scope']!='rollback_postcheck_only'
            or postcheck['journal_head']!=expected_head or not re.fullmatch(r'[0-9a-f]{64}',postcheck['source_generation_sha256'])
            or any(postcheck[k] is not False for k in ('operational_permit','production_authorized','rollback_executed'))):
            return result
        old=decode(original_raw)
        if (sha(original_raw)!=expected_original_sha256 or original_raw!=canonical(old)
            or set(old)!={'schema_version','environment','active_release','previous_release','production_authorized'}
            or type(old['schema_version']) is not int or old['schema_version']!=1
            or old['environment']!='REC' or old['production_authorized'] is not False
            or old['active_release']!=r['source']
            or (old['previous_release'] is not None and (not re.fullmatch(r'[0-9a-f]{40}',old['previous_release']) or old['previous_release']==r['source']))):
            return result
        current,raw=registry.active()
        if sha(raw)!=expected_current_sha256:
            return result
        if storage.read()!=r or registry.active()!=(current,raw):
            return result
        if raw!=original_raw:
            if current['active_release']!=r['target'] or current['previous_release']!=r['source']:
                return result
            if replace(registry.fd,'active.json',original_raw,expected_sha256=expected_current_sha256,owner=registry.owner)!=expected_original_sha256:
                return result
        if registry.active()!=(old,original_raw) or storage.read()!=r:
            return result
        result.update(status='PASS',pointer_sha256=expected_original_sha256,journal_head=expected_head)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
