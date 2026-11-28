"""Fail-closed REC rollback planning. Never restores data or changes Docker."""
import copy
import re
from rec_promotion_plan import manifest_config

HASH = r'[0-9a-f]{64}'
FLAGS = dict(rollback_executed=False, data_restore_authorized=False,
             data_restore_executed=False, activation_authorized=False,
             startup_authorized=False, production_authorized=False,
             live_state_verified=False)


def plan(current, current_raw, previous, previous_raw, *, pointer, observation, compatibility):
    checks = dict.fromkeys(('manifests','pointer','distinct_images','configuration',
                            'runtime_binding','compatibility','data_preservation'),False)
    result = dict(status='BLOCKED',action='MANUAL_REQUIRED',checks=checks,
                  scope='rollback_simulation',**FLAGS)
    try:
        a=manifest_config(current,current_raw)
        b=manifest_config(previous,previous_raw)
        checks['manifests']=True
        checks['pointer']=(set(pointer)=={'schema_version','active_release','previous_release','environment','production_authorized'}
            and type(pointer['schema_version']) is int and pointer['schema_version']==1
            and pointer['environment']=='REC' and pointer['production_authorized'] is False
            and pointer['active_release']==current['release_id']
            and pointer['previous_release']==previous['release_id']
            and current['release_id']!=previous['release_id'])
        checks['distinct_images']=current['image_id']!=previous['image_id']
        a,b=copy.deepcopy(a),copy.deepcopy(b)
        for config in (a,b):
            config['services']['dsig'].pop('image')
        checks['configuration']=a==b
        checks['runtime_binding']=(set(observation)=={'scope','environment','release_id','image_id',
            'volume_name','snapshot_sha256','generation','prod_locked','writes_quiesced'}
            and observation['scope']=='synthetic_rehearsal' and observation['environment']=='REC'
            and observation['release_id']==current['release_id']
            and observation['image_id']==current['image_id']
            and observation['volume_name']=='dsig-rec_dsig-data'
            and bool(re.fullmatch(HASH,observation['snapshot_sha256']))
            and bool(re.fullmatch(HASH,observation['generation']))
            and observation['prod_locked'] is True and observation['writes_quiesced'] is True)
        checks['compatibility']=(set(compatibility)=={'scope','source_image_id','target_image_id',
            'snapshot_sha256','generation','native_restore_verified','integrity_verified',
            'foreign_keys_verified','business_read_write_verified','schema_compatible',
            'current_snapshot_verified'}
            and compatibility['scope']=='synthetic_rehearsal'
            and compatibility['source_image_id']==current['image_id']
            and compatibility['target_image_id']==previous['image_id']
            and compatibility['snapshot_sha256']==observation['snapshot_sha256']
            and compatibility['generation']==observation['generation']
            and all(compatibility[k] is True for k in ('native_restore_verified','integrity_verified',
                'foreign_keys_verified','business_read_write_verified','schema_compatible','current_snapshot_verified')))
        checks['data_preservation']=checks['runtime_binding'] and checks['compatibility']
        if all(checks.values()):
            result.update(status='PASS',action='IMAGE_ONLY_REHEARSAL',
                          preserve_volume=True,restore_database=False)
    except (ValueError,KeyError,TypeError,AttributeError,IndexError):
        pass
    return result
