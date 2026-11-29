"""Pure rollback evidence contract. No live checks, data restore or Docker mutation."""
import re

SHA=r'[0-9a-f]{40}'
IMAGE=r'sha256:[0-9a-f]{64}'
HASH=r'[0-9a-f]{64}'
FIELDS={'environment','source','target','source_image','target_image','current_image',
        'volume_name','volume_identity_sha256','snapshot_sha256','generation_sha256',
        'journal_head','prod_locked','writes_quiesced','compatibility_verified','volume_preserved'}

def review(evidence,*,expected):
    result=dict(status='BLOCKED',action='MANUAL_REQUIRED',scope='rollback_contract_only',
                operational_permit=False,rollback_executed=False,data_restore_authorized=False,
                production_authorized=False,activation_executed=False,live_state_verified=False)
    try:
        e=evidence
        if type(e) is not dict or type(expected) is not dict or set(e)!=FIELDS or e!=expected:
            return result
        if (e['environment']!='REC' or e['source']==e['target']
            or any(not re.fullmatch(SHA,e[k]) for k in ('source','target'))
            or any(not re.fullmatch(IMAGE,e[k]) for k in ('source_image','target_image','current_image'))
            or e['source_image']==e['target_image'] or e['current_image']!=e['target_image']
            or e['volume_name']!='dsig-rec_dsig-data'
            or any(not re.fullmatch(HASH,e[k]) for k in ('volume_identity_sha256','snapshot_sha256','generation_sha256','journal_head'))
            or any(e[k] is not True for k in ('prod_locked','writes_quiesced','compatibility_verified','volume_preserved'))):
            return result
        result.update(status='PASS',action='REVIEW_IMAGE_ONLY_ROLLBACK',preserve_volume=True,restore_database=False)
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
