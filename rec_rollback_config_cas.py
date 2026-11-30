"""Low-level reverse configuration persistence under trusted caller's lock.
No Docker invocation, rollback authorization or data restore.
"""
from rec_operational_journal_contract import validate
from rec_private_atomic_replace import replace
from rec_registry_reader import read_private,sha
from rec_rollback_config_review import review

def install(storage,registry,fd,*,expected_head,expected_source_sha256,expected_target_sha256,owner=0):
    result=dict(status='BLOCKED',scope='rollback_configuration_persistence',operational_permit=False,
                rollback_executed=False,production_authorized=False,manual_review_required=False)
    try:
        r=storage.read()
        if validate(r)!='ROLLBACK_REQUIRED' or r['head']!=expected_head:
            return result
        pointer=registry.active()
        if pointer[0]['active_release'] not in (r['source'],r['target']):
            return result
        source,old=registry.release(r['source'])
        target,new=registry.release(r['target'])
        if sha(old)!=expected_source_sha256 or sha(new)!=expected_target_sha256:
            return result
        installed=read_private(fd,'compose.rec.approved.json',owner)
        checked=review(r,source,old,target,new,installed,expected_head=expected_head)
        if checked['status']!='PASS' or storage.read()!=r or registry.active()!=pointer:
            return result
        if registry.release(r['source'])!=(source,old) or registry.release(r['target'])!=(target,new):
            return result
        result['manual_review_required']=True
        actual=replace(fd,'compose.rec.approved.json',old,expected_sha256=expected_target_sha256,owner=owner)
        if actual==expected_source_sha256 and storage.read()==r:
            result.update(status='PASS',configuration_sha256=actual)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
