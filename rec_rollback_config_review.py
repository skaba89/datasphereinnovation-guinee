"""Read-only reverse configuration review. Does not execute rollback."""
from copy import deepcopy
from rec_promotion_plan import manifest_config
from rec_operational_journal_contract import validate
from rec_registry_reader import sha,decode

def review(record,source,source_raw,target,target_raw,installed_raw,*,expected_head):
    result=dict(status='BLOCKED',scope='rollback_configuration_review',operational_permit=False,
                production_authorized=False,rollback_executed=False,data_restore_authorized=False)
    try:
        if (validate(record)!='ROLLBACK_REQUIRED' or record['head']!=expected_head
            or source['release_id']!=record['source'] or target['release_id']!=record['target']
            or installed_raw!=target_raw or source['image_id']==target['image_id']):
            return result
        decode(source_raw)
        decode(target_raw)
        a,b=deepcopy(manifest_config(source,source_raw)),deepcopy(manifest_config(target,target_raw))
        for c in (a,b):
            c['services']['dsig'].pop('image')
        if a!=b:
            return result
        result.update(status='PASS',expected_installed_sha256=sha(target_raw),proposed_sha256=sha(source_raw),
                      journal_head=expected_head,preserve_volume=True,restore_database=False)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
