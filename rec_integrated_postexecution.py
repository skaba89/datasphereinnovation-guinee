"""Read-only postexecution consolidation. Not permission to commit."""
import subprocess
from rec_operational_postcheck_integration import review as protected
from rec_postcheck_readiness_integration import review as readiness
from rec_live_preflight import command
from rec_transaction_journal import digest

def review(storage,registry,baseline,canonical_raw,*,expected_head,expected_baseline_sha256,expected_pointer_sha256,invoke=command):
    result=dict(status='BLOCKED',scope='integrated_postexecution',operational_permit=False,production_authorized=False,activation_executed=False,commit_authorized=False)
    try:
        r=storage.read()
        def measure():
            a=protected(storage,registry,baseline,canonical_raw,expected_head=expected_head,
                expected_baseline_sha256=expected_baseline_sha256,expected_pointer_sha256=expected_pointer_sha256,invoke=invoke)
            b=readiness(storage,registry,canonical_raw,expected_head=expected_head,invoke=invoke)
            if any(x['status']!='PASS' or x['journal_head']!=expected_head for x in (a,b)):
                raise ValueError('postcheck')
            return [a,b]
        proof=measure()
        if measure()!=proof or storage.read()!=r:
            return result
        result.update(status='PASS',journal_head=expected_head,evidence_sha256=digest(proof),
                      business_validation_required=True,live_data_integrity_verified=False)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
