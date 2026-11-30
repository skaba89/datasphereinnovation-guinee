"""Read-only consolidation under caller-held deployment lock; no permit."""
import subprocess
from rec_activation_consumption_binding import review as authorization
from rec_replacement_preexecution_review import review as prerequisites
from rec_registry_reader import read_private
from rec_live_preflight import command
from rec_transaction_journal import digest

def review(storage,registry,fd,ledger,envelope,public_key,*,approved_pin,rehearsal_pin,expected,expected_head,owner=0,invoke=command):
    result=dict(status='BLOCKED',scope='integrated_preexecution',operational_permit=False,production_authorized=False,activation_executed=False)
    try:
        r=storage.read()
        args=dict(approved_pin=approved_pin,rehearsal_pin=rehearsal_pin,expected=expected,expected_head=expected_head)
        installed=read_private(fd,'compose.rec.approved.json',owner)
        def measure():
            a=authorization(storage,ledger,envelope,public_key,**args)
            b=prerequisites(storage,registry,installed,expected_head=expected_head,
                expected_source_generation_sha256=expected['source_generation_sha256'],
                expected_target_sha256=expected['config_sha256'],invoke=invoke)
            if any(x['status']!='PASS' or x['journal_head']!=expected_head for x in (a,b)):
                raise ValueError('prerequisite')
            return [a,b]
        proof=measure()
        if measure()!=proof or storage.read()!=r or read_private(fd,'compose.rec.approved.json',owner)!=installed:
            return result
        result.update(status='PASS',journal_head=expected_head,evidence_sha256=digest(proof),
                      independent_activation_authorization_required=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
