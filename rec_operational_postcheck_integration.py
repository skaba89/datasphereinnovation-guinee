"""Collect converging observations under caller-held global lock.
No writes, no commit authorization. Caller supplies authenticated baseline.
"""
from rec_operational_journal_contract import validate
from rec_operational_postactivation import collect
from rec_operational_protected_postcheck import review as protected_review
from rec_operational_pointer_plan import review as pointer_review
from rec_operational_commit_review import review as convergence
from rec_live_preflight import command
import subprocess

def review(storage,registry,baseline,canonical_raw,*,expected_head,expected_baseline_sha256,
           expected_pointer_sha256,invoke=command):
    result=dict(status='BLOCKED',scope='integrated_operational_postcheck',operational_permit=False,
                activation_executed=False,production_authorized=False,commit_authorized=False)
    try:
        record=storage.read()
        if validate(record)!='VERIFYING' or record['head']!=expected_head:
            return result
        target,raw=registry.release(record['target'])
        def measure():
            runtime=collect(record,target,raw,canonical_raw,expected_head=expected_head,invoke=invoke)
            protected=protected_review(record,baseline,target,expected_baseline_sha256=expected_baseline_sha256,
                                       expected_head=expected_head,invoke=invoke)
            pointer=pointer_review(registry,record,expected_head=expected_head,
                                   expected_pointer_sha256=expected_pointer_sha256,post_report=runtime)
            return runtime,protected,pointer
        reports=measure()
        checked=convergence(record,*reports,expected_head=expected_head,expected_baseline_sha256=expected_baseline_sha256)
        if checked['status']!='PASS':
            return result
        if measure()!=reports or storage.read()!=record or registry.release(record['target'])!=(target,raw):
            return result
        result.update(status='PASS',journal_head=expected_head,convergence_sha256=checked['convergence_sha256'],
                      pointer_plan=reports[2],volume_data_integrity_verified=False,business_validation_required=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
