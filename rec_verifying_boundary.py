"""Journal boundary after observed replacement; caller holds deployment lock.
No deployment permit or container mutation.
"""
import subprocess
from rec_operational_journal_contract import validate
from rec_backup_journal_gate import generation
from rec_live_preflight import command,preflight
from rec_operational_http_readiness import review as readiness
from rec_transaction_journal import digest
from rec_dynamic_alert_policy import RUNTIME

def advance(storage,registry,canonical_raw,*,expected_head,source_container_id,invoke=command):
    result=dict(status='BLOCKED',scope='verifying_boundary_only',operational_permit=False,
                production_authorized=False,activation_executed=False,manual_review_required=True)
    try:
        r=storage.read()
        if validate(r)!='ACTIVATING' or r['head']!=expected_head:
            return result
        pointer=registry.active()
        if pointer[0]['active_release']!=r['source']:
            return result
        target,raw=registry.release(r['target'])
        before=generation(target,invoke)
        if before[0]==source_container_id or raw!=canonical_raw:
            return result
        runtime=preflight(target,raw,canonical_raw,invoke=invoke)
        http=readiness(target,expected_generation_sha256=digest(list(before)),invoke=invoke)
        if (runtime['status']!='PASS' or set(runtime.get('checks',{}))!=RUNTIME
            or not all(v is True for v in runtime['checks'].values()) or http['status']!='PASS'):
            return result
        if generation(target,invoke)!=before or storage.read()!=r or registry.active()!=pointer or registry.release(r['target'])!=(target,raw):
            return result
        evidence=digest(dict(runtime=runtime,http=http,generation=list(before)))
        updated=storage.advance(transaction_id=r['transaction_id'],expected_head=expected_head,state='VERIFYING',evidence_sha256=evidence)
        if validate(updated)=='VERIFYING':
            result.update(status='PASS',journal_head=updated['head'],target_generation_sha256=digest(list(before)))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
