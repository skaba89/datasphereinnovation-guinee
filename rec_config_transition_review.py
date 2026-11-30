"""Review exact approved REC configuration transition; no file writes."""
from copy import deepcopy
from rec_promotion_plan import manifest_config
from rec_registry_reader import sha,decode
from rec_operational_journal_contract import validate

def review(record,source,source_raw,target,target_raw,installed_raw,*,expected_head):
    result=dict(status='BLOCKED',scope='rec_config_transition_review',
                operational_permit=False,production_authorized=False,activation_executed=False)
    try:
        if (validate(record)!='ACTIVATING' or record['head']!=expected_head
            or source['release_id']!=record['source'] or target['release_id']!=record['target']
            or source['image_id']==target['image_id'] or installed_raw!=source_raw):
            return result
        decode(source_raw)
        decode(target_raw)
        a,b=deepcopy(manifest_config(source,source_raw)),deepcopy(manifest_config(target,target_raw))
        for config in (a,b):
            config['services']['dsig'].pop('image')
        if a!=b:
            return result
        result.update(status='PASS',journal_head=expected_head,
                      expected_installed_sha256=sha(source_raw),proposed_sha256=sha(target_raw),
                      only_image_changed=True)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
