"""Low-level REC configuration persistence, not an activation entry point.
Caller must hold the global lock and independently authorize the mutation.
A failure after replace requires manual reconciliation, never automatic retry.
"""
from rec_config_transition_review import review
from rec_private_atomic_replace import replace
from rec_registry_reader import read_private,sha
from rec_operational_journal_contract import validate

def install(storage,registry,fd,*,expected_head,expected_source_sha256,expected_target_sha256,owner=0):
    result=dict(status='BLOCKED',scope='configuration_persistence_only',operational_permit=False,
                production_authorized=False,activation_executed=False,manual_review_required=False)
    try:
        r=storage.read()
        if validate(r)!='ACTIVATING' or r['head']!=expected_head:
            return result
        pointer=registry.active()
        if pointer[0]['active_release']!=r['source']:
            return result
        source,old=registry.release(r['source'])
        target,new=registry.release(r['target'])
        installed=read_private(fd,'compose.rec.approved.json',owner)
        if sha(old)!=expected_source_sha256 or sha(new)!=expected_target_sha256:
            return result
        checked=review(r,source,old,target,new,installed,expected_head=expected_head)
        if checked['status']!='PASS' or storage.read()!=r or registry.active()!=pointer:
            return result
        if registry.release(r['source'])!=(source,old) or registry.release(r['target'])!=(target,new):
            return result
        result['manual_review_required']=True
        actual=replace(fd,'compose.rec.approved.json',new,expected_sha256=expected_source_sha256,owner=owner)
        if actual!=expected_target_sha256 or storage.read()!=r:
            return result
        result.update(status='PASS',configuration_sha256=actual,manual_review_required=False)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
