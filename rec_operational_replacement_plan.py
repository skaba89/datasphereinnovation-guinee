"""Read-only command planning. Never invoke Docker or write configuration."""
import copy
from rec_promotion_plan import manifest_config
from rec_operational_journal_contract import validate
from rec_transaction_journal import digest
from rec_registry_reader import sha

def review(record,source,source_raw,target,target_raw,*,expected_head,expected_config_sha256):
    result=dict(status='BLOCKED',scope='rec_replacement_plan_only',operational_permit=False,
                activation_executed=False,production_authorized=False)
    try:
        if (validate(record)!='ACTIVATING' or record['head']!=expected_head
            or source['release_id']!=record['source'] or target['release_id']!=record['target']
            or source['image_id']==target['image_id'] or sha(target_raw)!=expected_config_sha256):
            return result
        a,b=copy.deepcopy(manifest_config(source,source_raw)),copy.deepcopy(manifest_config(target,target_raw))
        for config in (a,b):
            config['services']['dsig'].pop('image')
        if a!=b:
            return result
        # An executor must independently verify that the local reference resolves
        # to the pinned image ID and the canonical configuration is installed.
        args=['/usr/bin/docker','compose','--project-name','dsig-rec',
              '--project-directory','/etc/dsig-rec','--file','/etc/dsig-rec/compose.rec.approved.json',
              'up','--detach','--no-deps','--no-build','--pull','never','--force-recreate','dsig']
        result.update(status='PASS',command_plan=args,command_plan_sha256=digest(args),
                      image_id=target['image_id'],configuration_sha256=expected_config_sha256,
                      preserve_volume=True,local_image_verification_required=True)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
