"""Integrate rollback planning with a rehearsal journal, never a live rollback."""
from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry
from rec_transaction_journal import Journal, validate, digest
from rec_rollback_policy import plan
from rec_recovery_policy import decide


def review(*, registry, lock, journal, observation, compatibility, recovery_observation, owner=0):
    with exclusive_lock(lock,owner), Registry(registry,owner=owner) as store, Journal(journal,owner) as log:
        record=log.read()
        state=validate(record)
        pointer,snapshot=store.active()
        if state not in ('ACTIVATING','VERIFYING','ROLLBACK_REQUIRED') or pointer['active_release']!=record['source']:
            raise ValueError('unexpected rehearsal state')
        if recovery_observation.get('active_release')!=pointer['active_release']:
            raise ValueError('pointer observation mismatch')
        recovery=decide(record,recovery_observation)
        if recovery['action']!='REVIEW_ROLLBACK_EVIDENCE':
            raise ValueError('ambiguous recovery state')
        source,source_raw=store.release(record['source'])
        target,target_raw=store.release(record['target'])
        # Model the candidate as active in an isolated hypothetical rollback.
        # Never write this hypothetical pointer to the actual registry.
        hypothetical=dict(pointer,active_release=record['target'],previous_release=record['source'])
        report=plan(target,target_raw,source,source_raw,pointer=hypothetical,
                    observation=observation,compatibility=compatibility)
        evidence=digest(dict(recovery=recovery,rollback=report,
                             observation=observation,compatibility=compatibility))
        if (store.active()[1]!=snapshot or store.release(record['source'])!=(source,source_raw)
                or store.release(record['target'])!=(target,target_raw)):
            raise ValueError('registry changed during rollback review')
        if state!='ROLLBACK_REQUIRED':
            record=log.advance(record['transaction_id'],record['head'],'ROLLBACK_REQUIRED',evidence)
        if report['status']=='PASS':
            # This is a completed simulation, not evidence of a real rollback.
            record=log.advance(record['transaction_id'],record['head'],'ROLLED_BACK',evidence)
        else:
            record=log.advance(record['transaction_id'],record['head'],'MANUAL_REQUIRED',evidence)
        return dict(report,journal_state=validate(record),automatic_resume=False,
                    activation_executed=False,transaction_id=record['transaction_id'])
