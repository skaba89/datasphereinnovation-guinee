"""Read-only transaction recovery review under the deployment lock."""
from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry
from rec_transaction_journal import Journal, validate, digest
import subprocess

def review(*, registry, lock, journal, owner=0):
    result=dict(status='BLOCKED',action='MANUAL_REQUIRED',automatic_resume=False,
                production_authorized=False,activation_executed=False,rollback_executed=False)
    try:
        with exclusive_lock(lock,owner), Registry(registry,owner=owner) as store, Journal(journal,owner) as log:
            record=log.read()
            state=validate(record)
            pointer,raw=store.active()
            source=store.release(record['source'])
            target=store.release(record['target'])
            if pointer['active_release'] not in (record['source'],record['target']):
                return result
            if (log.read()!=record or store.active()[1]!=raw
                or store.release(record['source'])!=source or store.release(record['target'])!=target):
                return result
            result.update(journal_state=state,journal_head=record['head'],
                          transaction_id=record['transaction_id'],
                          registry_observation_sha256=digest(pointer),
                          pointer_position=('SOURCE' if pointer['active_release']==record['source'] else 'TARGET'),
                          registry_stable=True,
                          recovery_requires_runtime_measurement=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
