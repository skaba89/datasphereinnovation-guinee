"""Integrate REC evidence and approval in a rehearsal only.

All supplied runtime and backup observations are rehearsal inputs, not live proof.
No Docker actions, active pointer writes, or real deployment capabilities.
"""
import hashlib
import os
import re

from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry, sha
from rec_transaction_journal import Journal, validate, digest
from rec_backup_receipt import validate as validate_backup
from rec_approval_replay import consume
from prod_authorization import canonical

FLAGS = dict(activation_authorized=False, activation_executed=False,
             startup_authorized=False, production_authorized=False,
             live_state_verified=False)


class Rehearsal:
    def __init__(self, *, registry, lock, journal, ledger, owner=0):
        self.registry, self.lock, self.journal, self.ledger = registry, lock, journal, ledger
        self.owner = owner

    def prepare(self, target, qualification, ci, image, *, runtime_report):
        with exclusive_lock(self.lock,self.owner), Registry(self.registry,owner=self.owner) as registry, Journal(self.journal,self.owner) as journal:
            registry.inventory()
            pointer, _ = registry.active()
            source = pointer['active_release']
            report = registry.simulate(target,qualification,ci,image)
            if report['status'] != 'PASS' or not self.runtime_ok(runtime_report):
                raise ValueError('preparation evidence rejected')
            evidence = digest(dict(plan=report,runtime=runtime_report,
                                   qualification_sha256=sha(qualification),ci_sha256=sha(ci),image=image))
            return journal.prepare(source,target,evidence)

    @staticmethod
    def runtime_ok(report):
        # Only accepts explicitly synthetic observations; never claims a live measurement.
        return (isinstance(report,dict) and set(report)=={'status','scope','checks'}
                and report['scope']=='synthetic_rehearsal' and report['status']=='PASS'
                and isinstance(report['checks'],dict) and set(report['checks'])==
                {'identity','health','isolation','networks','mounts','prod_locked'}
                and all(v is True for v in report['checks'].values()))

    def _bound(self, registry, journal, state):
        record=journal.read()
        if validate(record)!=state or registry.active()[0]['active_release']!=record['source']:
            raise ValueError('unexpected journal or active release')
        before,_=registry.release(record['source'])
        after,_=registry.release(record['target'])
        return record,before,after

    def backup(self, receipt, *, container_id, started_at, archive_sha256):
        with exclusive_lock(self.lock,self.owner), Registry(self.registry,owner=self.owner) as registry, Journal(self.journal,self.owner) as journal:
            record,before,_=self._bound(registry,journal,'PREPARED')
            report=validate_backup(receipt,transaction_id=record['transaction_id'],
                source=record['source'],target=record['target'],image_id=before['image_id'],
                container_id=container_id,started_at=started_at,archive_sha256=archive_sha256)
            if report['status']!='PASS':
                raise ValueError('backup receipt rejected')
            return journal.advance(record['transaction_id'],record['head'],'BACKUP_VERIFIED',
                                   digest(receipt))

    def approve(self, envelope, public_key, *, approved_pin, receipt, nonce):
        with exclusive_lock(self.lock,self.owner), Registry(self.registry,owner=self.owner) as registry, Journal(self.journal,self.owner) as journal:
            record,before,after=self._bound(registry,journal,'BACKUP_VERIFIED')
            if digest(receipt)!=record['events'][-1]['evidence_sha256']:
                raise ValueError('backup receipt changed')
            expected=dict(transaction_id=record['transaction_id'],source=record['source'],
                target=record['target'],image_id=after['image_id'],
                config_sha256=after['configuration_sha256'],backup_sha256=receipt['archive_sha256'],
                evidence_sha256=record['events'][0]['evidence_sha256'],
                journal_head=record['head'],nonce=nonce)
            report=consume(self.ledger,envelope,public_key,approved_pin=approved_pin,expected=expected)
            if report['status']!='PASS' or report['nonce_consumed'] is not True:
                raise ValueError('approval rejected or already consumed')
            # A crash here burns the approval. No automatic retry or activation.
            return journal.advance(record['transaction_id'],record['head'],'AUTHORIZED',
                                   hashlib.sha256(canonical(envelope)).hexdigest())

    def recovery(self):
        with exclusive_lock(self.lock,self.owner), Journal(self.journal,self.owner) as journal:
            result=journal.recovery()
            # Ledger and journal are separate durable resources: never resume automatically.
            return dict(result,automatic_resume=False,**FLAGS)

    def finish(self, *, synthetic_checks):
        with exclusive_lock(self.lock,self.owner), Registry(self.registry,owner=self.owner) as registry, Journal(self.journal,self.owner) as journal:
            record,_,_=self._bound(registry,journal,'AUTHORIZED')
            if not self.runtime_ok(synthetic_checks):
                raise ValueError('rehearsal checks rejected')
            proof=digest(synthetic_checks)
            for state in ('ACTIVATING','VERIFYING','COMMITTED'):
                record=journal.advance(record['transaction_id'],record['head'],state,proof)
            return dict(status='PASS',scope='rehearsal_only',state=validate(record),
                        transaction_id=record['transaction_id'],**FLAGS)
