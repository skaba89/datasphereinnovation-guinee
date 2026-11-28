"""Journal-bound evidence preparation and revalidation for REC rehearsal.

No operational activation, no registry mutation, no signed authorization.
The original evidence must be supplied again; nothing sensitive is persisted.
"""
from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry
from rec_transaction_journal import Journal,validate
from rec_promotion_evidence_binding import capture,revalidate,FLAGS


class BoundPreparation:
    def __init__(self,*,registry,lock,journal,owner=0):
        self.registry,self.lock,self.journal,self.owner=registry,lock,journal,owner

    def prepare(self,target,qualification,ci,image):
        with exclusive_lock(self.lock,self.owner), Registry(self.registry,owner=self.owner) as registry, Journal(self.journal,self.owner) as journal:
            proof=capture(registry,target,qualification,ci,image)
            binding=proof['binding']
            record=journal.prepare(binding['source'],binding['target'],proof['binding_sha256'])
            return dict(status='PASS',transaction_id=record['transaction_id'],
                        journal_head=record['head'],binding_sha256=proof['binding_sha256'],**FLAGS)

    def review(self,transaction_id,expected_head,qualification,ci,image):
        try:
            with exclusive_lock(self.lock,self.owner), Registry(self.registry,owner=self.owner) as registry, Journal(self.journal,self.owner) as journal:
                record=journal.read()
                state=validate(record)
                if (state not in ('PREPARED','BACKUP_VERIFIED','AUTHORIZED')
                        or record['transaction_id']!=transaction_id or record['head']!=expected_head
                        or registry.active()[0]['active_release']!=record['source']):
                    raise ValueError('unexpected transaction')
                proof=revalidate(registry,record['target'],qualification,ci,image,
                                 expected_sha256=record['events'][0]['evidence_sha256'])
                if proof['status']!='PASS' or journal.read()!=record:
                    raise ValueError('binding changed')
                return dict(status='PASS',transaction_id=transaction_id,journal_head=expected_head,
                            binding_sha256=proof['binding_sha256'],state=state,**FLAGS)
        except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
            return dict(status='BLOCKED',**FLAGS)
