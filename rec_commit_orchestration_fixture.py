"""Exercise commit composition in isolated fixtures only; not a live entry point."""
from rec_pointer_cas_integration import install
from rec_operational_commit_boundary import close
from rec_operational_journal_contract import validate

def exercise(storage,registry,postcheck,*,expected_head,expected_pointer_sha256,expected_business_sha256):
    result=dict(status='BLOCKED',scope='commit_orchestration_fixture',operational_permit=False,production_authorized=False,manual_review_required=True)
    try:
        r=storage.read()
        if validate(r)!='VERIFYING' or r['head']!=expected_head:
            return result
        import re
        if not re.fullmatch(r'[0-9a-f]{64}',expected_business_sha256):
            return result
        persisted=install(storage,registry,postcheck,expected_head=expected_head,
            expected_pointer_sha256=expected_pointer_sha256,expected_convergence_sha256=postcheck['convergence_sha256'])
        if persisted['status']!='PASS':
            return result
        final=close(storage,registry,postcheck,persisted,expected_head=expected_head,expected_business_sha256=expected_business_sha256)
        if final['status']=='PASS':
            result.update(status='PASS',journal_head=final['journal_head'],manual_review_required=False)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
