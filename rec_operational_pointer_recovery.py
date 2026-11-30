"""Read-only classification of journal/pointer divergence; never resumes writes."""
from rec_operational_journal_contract import validate
from rec_registry_reader import sha

def review(record,pointer,raw,*,expected_head,expected_pointer_sha256):
    result=dict(status='BLOCKED',action='MANUAL_REQUIRED',scope='operational_pointer_recovery',
                automatic_resume=False,operational_permit=False,production_authorized=False,
                activation_executed=False)
    try:
        state=validate(record)
        if record['head']!=expected_head or sha(raw)!=expected_pointer_sha256:
            return result
        from rec_registry_reader import decode
        if decode(raw)!=pointer or set(pointer)!={'schema_version','environment','active_release','previous_release','production_authorized'}:
            return result
        if (type(pointer['schema_version']) is not int or pointer['schema_version']!=1
            or pointer['environment']!='REC' or pointer['production_authorized'] is not False):
            return result
        if state=='VERIFYING':
            if pointer['active_release']==record['source']:
                result['action']='REVIEW_BEFORE_POINTER_REPLACEMENT'
            elif pointer['active_release']==record['target'] and pointer['previous_release']==record['source']:
                result['action']='REVIEW_POINTER_REPLACED_BEFORE_COMMIT'
        elif state=='COMMITTED' and pointer['active_release']==record['target'] and pointer['previous_release']==record['source']:
            result.update(status='PASS',action='AUDIT_ONLY')
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
