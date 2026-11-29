"""Read-only integration of actual registry, rehearsal journal and signed approval.
No nonce consumption, operational permit, or mutation. Qualification digest must
come from separately trusted evidence; backup byte review is not a restore test.
"""
from pathlib import Path
import os
import subprocess
from rec_registry_cli import exclusive_lock,evidence
from rec_registry_reader import Registry,checked_dir,read_private,decode
from rec_transaction_journal import Journal,validate,digest
from rec_promotion_evidence_binding import revalidate
from rec_persisted_backup_review import review as backup_review
from rec_approval_revalidation import review_historical
from rec_operational_source_measurement import collect
from rec_operational_binding_assembly import assemble
from rec_operational_approval import verify
from rec_live_preflight import command

def review(*,registry,lock,journal,evidence_root,backup_root,canonical_path,
           expected_head,receipt,rehearsal_envelope,rehearsal_public,rehearsal_pin,
           rehearsal_ledger,operational_envelope,operational_public,operational_pin,
           qualification_sha256,expected_nonce,owner=0,invoke=command):
    result=dict(status='BLOCKED',scope='locked_operational_signature_review',
                operational_permit=False,activation_executed=False,production_authorized=False,
                nonce_consumed=False,independent_restore_verified=False)
    try:
        with exclusive_lock(Path(lock),owner),Registry(registry,owner=owner) as store,Journal(journal,owner) as log:
            record=log.read()
            if validate(record)!='AUTHORIZED' or record['head']!=expected_head:
                return result
            pointer=store.active()
            if pointer[0]['active_release']!=record['source']:
                return result
            source=store.release(record['source'])
            target=store.release(record['target'])
            proofs=evidence(evidence_root,record['target'],owner)
            args=(store,record['target'],*proofs)
            if revalidate(*args,expected_sha256=record['events'][0]['evidence_sha256'])['status']!='PASS':
                return result
            backup=backup_review(record,backup_root,source[0],expected_head=expected_head,owner=owner)
            if backup['status']!='PASS' or backup['archive_bytes_verified'] is not True:
                return result
            history=review_historical(record,receipt,rehearsal_envelope,rehearsal_public,
                approved_pin=rehearsal_pin,ledger=rehearsal_ledger,target_manifest=target[0],
                source_manifest=source[0],expected_head=expected_head)
            path=Path(canonical_path)
            fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                checked_dir(fd,owner)
                raw=read_private(fd,path.name,owner)
                observed=collect(store,log,expected_head=expected_head,canonical_raw=raw,invoke=invoke)
                assembled=assemble(record,target[0],receipt,observed,history,
                    qualification_sha256=qualification_sha256,nonce=expected_nonce)
                if assembled['status']!='PASS':
                    return result
                def signature():
                    return verify(operational_envelope,operational_public,approved_pin=operational_pin,
                                  rehearsal_pin=rehearsal_pin,expected=assembled['bindings'])['status']=='PASS'
                if not signature():
                    return result
                if (collect(store,log,expected_head=expected_head,canonical_raw=raw,invoke=invoke)!=observed
                    or read_private(fd,path.name,owner)!=raw or log.read()!=record or store.active()!=pointer
                    or store.release(record['source'])!=source or store.release(record['target'])!=target
                    or evidence(evidence_root,record['target'],owner)!=proofs
                    or backup_review(record,backup_root,source[0],expected_head=expected_head,owner=owner)!=backup
                    or review_historical(record,receipt,rehearsal_envelope,rehearsal_public,
                         approved_pin=rehearsal_pin,ledger=rehearsal_ledger,target_manifest=target[0],
                         source_manifest=source[0],expected_head=expected_head)!=history
                    or not signature()):
                    return result
                result.update(status='PASS',transaction_id=record['transaction_id'],journal_head=expected_head,
                              bindings_sha256=digest(assembled['bindings']),qualification_digest_externally_supplied=True)
            finally:
                os.close(fd)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
