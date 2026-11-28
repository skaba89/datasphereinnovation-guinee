"""Read-only binding of promotion preparation to exact registry evidence.

This is not a signed authorization and never changes the registry or runtime.
Callers must hold the global deployment lock across capture and comparison.
"""
from rec_registry_reader import sha, decode
from rec_transaction_journal import digest

FLAGS=dict(activation_authorized=False,activation_executed=False,
           startup_authorized=False,production_authorized=False,
           live_state_verified=False)


def capture(registry,target,qualification,ci,image):
    registry.inventory()
    pointer,raw=registry.active()
    source=pointer['active_release']
    before,before_config=registry.release(source)
    after,after_config=registry.release(target)
    decode(qualification)
    decode(ci)
    plan=registry.simulate(target,qualification,ci,image)
    if plan['status']!='PASS':
        raise ValueError('promotion evidence rejected')
    binding=dict(schema_version=1,environment='REC',source=source,target=target,
                 pointer_sha256=sha(raw),source_manifest_sha256=digest(before),
                 target_manifest_sha256=digest(after),
                 source_config_sha256=sha(before_config),
                 target_config_sha256=sha(after_config),
                 qualification_sha256=sha(qualification),ci_sha256=sha(ci),
                 image_report_sha256=digest(image),plan_sha256=digest(plan))
    if (registry.active()[1]!=raw or registry.release(source)!=(before,before_config)
            or registry.release(target)!=(after,after_config)):
        raise ValueError('registry changed during capture')
    return dict(status='PASS',scope='promotion_evidence_binding',
                binding=binding,binding_sha256=digest(binding),**FLAGS)


def revalidate(registry,target,qualification,ci,image,*,expected_sha256):
    try:
        report=capture(registry,target,qualification,ci,image)
        if report['binding_sha256']!=expected_sha256:
            raise ValueError('prepared evidence changed')
        return report
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        return dict(status='BLOCKED',scope='promotion_evidence_binding',**FLAGS)
