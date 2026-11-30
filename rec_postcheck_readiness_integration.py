"""Read-only combined runtime and HTTP evidence; not an operational permit."""
import subprocess
from rec_operational_journal_contract import validate
from rec_operational_postactivation import collect
from rec_operational_http_readiness import review as readiness
from rec_live_preflight import command
from rec_transaction_journal import digest

def review(storage,registry,canonical_raw,*,expected_head,invoke=command):
    result=dict(status='BLOCKED',scope='postcheck_readiness_integration',operational_permit=False,production_authorized=False,activation_executed=False,business_validation_verified=False)
    try:
        r=storage.read()
        if validate(r)!='VERIFYING' or r['head']!=expected_head:
            return result
        target,raw=registry.release(r['target'])
        runtime=collect(r,target,raw,canonical_raw,expected_head=expected_head,invoke=invoke)
        if runtime['status']!='PASS':
            return result
        http=readiness(target,expected_generation_sha256=runtime['target_generation_sha256'],invoke=invoke)
        if http['status']!='PASS' or http['generation_sha256']!=runtime['target_generation_sha256']:
            return result
        if collect(r,target,raw,canonical_raw,expected_head=expected_head,invoke=invoke)!=runtime or storage.read()!=r or registry.release(r['target'])!=(target,raw):
            return result
        result.update(status='PASS',journal_head=expected_head,generation_sha256=runtime['target_generation_sha256'],evidence_sha256=digest([runtime,http]))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
