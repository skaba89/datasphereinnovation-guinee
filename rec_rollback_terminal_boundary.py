"""Close rollback contract under caller-held lock; no runtime or data mutation.
Independent business validation and authenticated baseline are mandatory caller duties.
"""
import re
from rec_operational_journal_contract import validate
from rec_rollback_postcheck import review
from rec_operational_http_readiness import review as readiness
from rec_transaction_journal import digest
from rec_registry_reader import read_private,sha
from rec_live_preflight import command
import subprocess

def close(storage,registry,fd,baseline,*,expected_head,expected_baseline_sha256,
          expected_business_sha256,expected_pointer_sha256,owner=0,invoke=command):
    result=dict(status='BLOCKED',scope='rollback_terminal_contract',operational_permit=False,
                production_authorized=False,rollback_executed=False,manual_review_required=True)
    try:
        r=storage.read()
        if validate(r)!='ROLLBACK_REQUIRED' or r['head']!=expected_head or not re.fullmatch(r'[0-9a-f]{64}',expected_business_sha256):
            return result
        pointer=registry.active()
        if pointer[0]['active_release']!=r['source'] or sha(pointer[1])!=expected_pointer_sha256:
            return result
        source,raw=registry.release(r['source'])
        installed=read_private(fd,'compose.rec.approved.json',owner)
        def measure():
            report=review(r,source,raw,installed,baseline,expected_head=expected_head,
                          expected_baseline_sha256=expected_baseline_sha256,invoke=invoke)
            if report['status']!='PASS':
                raise ValueError('runtime')
            http=readiness(source,expected_generation_sha256=report['source_generation_sha256'],invoke=invoke)
            if http['status']!='PASS':
                raise ValueError('readiness')
            return report,http
        proof=measure()
        if (measure()!=proof or storage.read()!=r or registry.active()!=pointer
            or registry.release(r['source'])!=(source,raw)
            or read_private(fd,'compose.rec.approved.json',owner)!=installed):
            return result
        updated=storage.advance(transaction_id=r['transaction_id'],expected_head=expected_head,
            state='ROLLED_BACK',evidence_sha256=digest([list(proof),expected_business_sha256]))
        if validate(updated)=='ROLLED_BACK':
            result.update(status='PASS',journal_head=updated['head'],manual_review_required=False,
                          business_digest_externally_supplied=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
