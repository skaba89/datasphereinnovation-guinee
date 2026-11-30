"""Persist the contract authorization, never execute activation.

Trusted operator must supply independently established authority pins and
qualification digest. This is not a deployment permit or a restore verification.
No CLI or automatic invocation is provided.
"""
from pathlib import Path
from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry
from rec_transaction_journal import Journal,digest
from rec_operational_review_locked import review_locked
from rec_operational_prepare_review import review as prepare_review
from rec_operational_journal_storage import Storage
from rec_operational_consumption import consume
from rec_operational_ledger_observation import review as observe
from rec_operational_consumption_journal_audit import review as audit
from rec_operational_approval import PATTERNS

def authorize(*,registry,lock,journal,operational_directory,operational_ledger,owner=0,**inputs):
    result=dict(status='BLOCKED',scope='operational_contract_persistence_only',
                operational_permit=False,activation_executed=False,production_authorized=False,
                automatic_resume=False,manual_review_required=False)
    try:
        with exclusive_lock(Path(lock),owner),Registry(registry,owner=owner) as store,Journal(journal,owner) as log,Storage(operational_directory,owner=owner) as storage:
            signed=inputs['operational_envelope']
            public=inputs['operational_public']
            # Select only the signed binding fields. The locked review recomputes
            # these from independent observations; digest equality is mandatory.
            bindings={k:signed['payload'][k] for k in PATTERNS}
            checked=review_locked(store=store,log=log,owner=owner,**inputs)
            plan=prepare_review(bindings,checked,expected=bindings)
            if plan['status']!='PASS':
                return result
            # Never overwrite or resume an existing contract, even PREPARED.
            result['manual_review_required']=True
            record=storage.create(plan['record'])
            args=dict(approved_pin=inputs['operational_pin'],rehearsal_pin=inputs['rehearsal_pin'],expected=bindings)
            if review_locked(store=store,log=log,owner=owner,**inputs)!=checked:
                return result
            proof=consume(operational_ledger,signed,public,**args)
            if proof['status']!='PASS' or proof['nonce_consumed'] is not True:
                return result
            observed=observe(operational_ledger,signed,public,**args)
            if observed['status']!='PASS':
                return result
            updated=storage.advance(transaction_id=record['transaction_id'],expected_head=record['head'],
                                    state='AUTHORIZED',evidence_sha256=digest(observed))
            final=audit(storage,operational_ledger,signed,public,expected_head=updated['head'],**args)
            if final['status']!='PASS':
                return result
            result.update(status='PASS',manual_review_required=False,journal_head=updated['head'],
                          contract_nonce_consumed=True,independent_restore_verified=False)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
