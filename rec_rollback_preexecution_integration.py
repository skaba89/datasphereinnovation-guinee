"""Read-only rollback preparation; independent authorization remains required."""
import subprocess
from rec_operational_journal_contract import validate
from rec_rollback_failed_target_identity import review as identity
from rec_rollback_command_plan import review as plan
from rec_operational_local_image_review import review as image
from rec_registry_reader import read_private
from rec_live_preflight import command
from rec_transaction_journal import digest

def review(storage,registry,fd,*,expected_head,expected_container_id,owner=0,invoke=command):
    result=dict(status='BLOCKED',scope='rollback_preexecution_integration',operational_permit=False,production_authorized=False,rollback_executed=False)
    try:
        r=storage.read()
        if validate(r)!='ROLLBACK_REQUIRED' or r['head']!=expected_head:
            return result
        pointer=registry.active()
        if pointer[0]['active_release'] not in (r['source'],r['target']):
            return result
        source,old=registry.release(r['source'])
        target,new=registry.release(r['target'])
        installed=read_private(fd,'compose.rec.approved.json',owner)
        def measure():
            a=identity(target,expected_container_id=expected_container_id,invoke=invoke)
            b=image(source,invoke=invoke)
            c=plan(r,source,old,target,new,installed,expected_head=expected_head)
            if any(x['status']!='PASS' for x in (a,b,c)):
                raise ValueError('rollback prerequisites')
            return [a,b,c]
        proof=measure()
        if (measure()!=proof or storage.read()!=r or registry.active()!=pointer
            or registry.release(r['source'])!=(source,old) or registry.release(r['target'])!=(target,new)
            or read_private(fd,'compose.rec.approved.json',owner)!=installed):
            return result
        result.update(status='PASS',journal_head=expected_head,evidence_sha256=digest(proof),
                      independent_authorization_required=True,write_quiescence_verified=False)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
