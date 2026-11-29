"""Read-only rollback rehearsal preview under the deployment lock."""
from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry
from rec_transaction_journal import Journal,validate,digest
from rec_rollback_policy import plan
from rec_recovery_policy import decide

def preview(*,registry,lock,journal,observation,compatibility,recovery_observation,owner=0):
    result=dict(status='BLOCKED',scope='rollback_readonly_preview',journal_modified=False,
                rollback_executed=False,data_restore_executed=False,production_authorized=False)
    try:
        with exclusive_lock(lock,owner), Registry(registry,owner=owner) as store, Journal(journal,owner) as log:
            record=log.read()
            if validate(record) not in ('ACTIVATING','VERIFYING','ROLLBACK_REQUIRED'):
                return result
            pointer,raw=store.active()
            if pointer['active_release']!=record['source']:
                return result
            recovery=decide(record,recovery_observation)
            if recovery['action']!='REVIEW_ROLLBACK_EVIDENCE':
                return result
            source=store.release(record['source'])
            target=store.release(record['target'])
            hypothetical=dict(pointer,active_release=record['target'],previous_release=record['source'])
            report=plan(*target,*source,pointer=hypothetical,observation=observation,compatibility=compatibility)
            if report['status']!='PASS' or report.get('preserve_volume') is not True or report.get('restore_database') is not False:
                return result
            if log.read()!=record or store.active()[1]!=raw or store.release(record['source'])!=source or store.release(record['target'])!=target:
                return result
            result.update(status='PASS',journal_head=record['head'],plan_sha256=digest(report))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
