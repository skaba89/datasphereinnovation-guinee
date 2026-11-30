"""Review actual replacement prerequisites under caller-held lock; no execution."""
from rec_config_transition_review import review as config_review
from rec_operational_replacement_plan import review as replacement_review
from rec_operational_local_image_review import review as image_review
from rec_backup_journal_gate import generation
from rec_transaction_journal import digest
from rec_live_preflight import command
from rec_registry_reader import sha
import subprocess

def review(storage,registry,installed_raw,*,expected_head,expected_source_generation_sha256,expected_target_sha256,invoke=command):
    result=dict(status='BLOCKED',scope='replacement_preexecution_review',operational_permit=False,
                production_authorized=False,activation_executed=False)
    try:
        r=storage.read()
        pointer=registry.active()
        if pointer[0]['active_release']!=r['source']:
            return result
        source,old=registry.release(r['source'])
        target,new=registry.release(r['target'])
        cfg=config_review(r,source,old,target,new,installed_raw,expected_head=expected_head)
        if cfg['status']!='PASS' or sha(new)!=expected_target_sha256:
            return result
        before=generation(source,invoke)
        if digest(list(before))!=expected_source_generation_sha256:
            return result
        a=image_review(source,invoke=invoke)
        b=image_review(target,invoke=invoke)
        plan=replacement_review(r,source,old,target,new,expected_head=expected_head,expected_config_sha256=expected_target_sha256)
        if any(x['status']!='PASS' for x in (a,b,plan)):
            return result
        if (generation(source,invoke)!=before or storage.read()!=r or registry.active()!=pointer
            or registry.release(r['source'])!=(source,old) or registry.release(r['target'])!=(target,new)):
            return result
        result.update(status='PASS',journal_head=expected_head,review_sha256=digest([cfg,a,b,plan]),
                      independent_activation_authorization_required=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
