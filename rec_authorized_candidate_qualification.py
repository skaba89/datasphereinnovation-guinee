"""Run only the existing isolated Docker qualification for an authorized rehearsal.
Never changes the journal, active pointer, live REC or PROD.
"""
import subprocess
from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry
from rec_transaction_journal import Journal,validate,digest
from rec_isolated_docker_lifecycle import execute,qualification_command

def qualify(*,registry,lock,journal,expected_head,owner=0,invoke=qualification_command):
    result=dict(status='BLOCKED',scope='authorized_candidate_qualification',
                operational_permit=False,production_authorized=False,
                activation_executed=False,journal_modified=False)
    try:
        with exclusive_lock(lock,owner), Registry(registry,owner=owner) as store, Journal(journal,owner) as log:
            record=log.read()
            pointer,raw=store.active()
            if validate(record)!='AUTHORIZED' or record['head']!=expected_head or pointer['active_release']!=record['source']:
                return result
            source=store.release(record['source'])
            target=store.release(record['target'])
            proof=execute(record,source[0],target[0],expected_head=expected_head,invoke=invoke,consolidated=True)
            if (proof['status']!='PASS' or proof['scope']!='isolated_consolidated_lifecycle'
                or proof['cleanup_independently_verified'] is not True
                or proof['manual_review_required'] is not False
                or proof['operational_permit'] is not False
                or proof['production_authorized'] is not False
                or proof['activation_executed'] is not False):
                return result
            if log.read()!=record or store.active()[1]!=raw or store.release(record['source'])!=source or store.release(record['target'])!=target:
                return result
            result.update(status='PASS',journal_head=expected_head,transaction_id=record['transaction_id'],
                          qualification_sha256=digest(proof))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
