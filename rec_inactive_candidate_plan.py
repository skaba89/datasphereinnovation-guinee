"""Read-only registry registration plan. Never writes a release or active pointer."""
from rec_promotion_plan import manifest_config
from rec_transaction_journal import digest
from rec_registry_reader import sha

def review(registry,manifest,config):
    checks=dict(manifest=False,distinct=False,configuration=False,stable=False)
    result=dict(status='BLOCKED',checks=checks,scope='inactive_candidate_plan',
                registry_modified=False,operational_permit=False,production_authorized=False,
                activation_executed=False)
    try:
        manifest_config(manifest,config)
        checks['manifest']=True
        pointer,raw=registry.active()
        entries=registry.inventory()
        source,source_config=registry.release(pointer['active_release'])
        target=manifest['release_id']
        checks['distinct']=target not in {x['release_id'] for x in entries} and manifest['image_id']!=source['image_id']
        from rec_registry_reader import decode
        a,b=decode(source_config),decode(config)
        a['services']['dsig']['image']=b['services']['dsig']['image']
        checks['configuration']=a==b
        checks['stable']=registry.active()[1]==raw and registry.inventory()==entries and registry.release(pointer['active_release'])==(source,source_config)
        if all(checks.values()):
            result.update(status='PASS',source=source['release_id'],target=target,
                          manifest_sha256=digest(manifest),config_sha256=sha(config),pointer_sha256=sha(raw))
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
