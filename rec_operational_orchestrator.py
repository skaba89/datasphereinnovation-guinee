"""Operator-driven REC transaction. Integrates the existing contracts with the real executor.

Every phase is a separate explicit call holding the global lock. Nothing is
resumed, retried or rolled back automatically, and an attempt marker is durable
before each container mutation so an interrupted phase can never be replayed.
"""
import base64
import hashlib
import os
import re
import secrets
import subprocess
import time
from contextlib import contextmanager
from dataclasses import dataclass, fields
from pathlib import Path

from prod_authorization import canonical as sign_bytes
from rec_activation_boundary import advance as activation_boundary
from rec_activation_consumption_binding import review as activation_authorization
from rec_approval_revalidation import review_historical
from rec_authority_revocation import review as revocation_review
from rec_config_cas_integration import install as install_config
from rec_failure_boundary import record_failure
from rec_fresh_backup_journal import bind as fresh_backup
from rec_fresh_backup_journal import persist
from rec_integrated_postexecution import review as postexecution
from rec_integrated_preexecution import review as preexecution
from rec_live_preflight import DOCKER, REC, command, inspect, preflight
from rec_operational_approval import PATTERNS
from rec_operational_authorize_contract import authorize as authorize_contract
from rec_operational_baseline_persistence import record as record_baseline
from rec_operational_binding_assembly import assemble
from rec_operational_commit_boundary import close as close_commit
from rec_operational_executor import execute, stop_command
from rec_operational_http_readiness import probe, review as http_readiness
from rec_operational_journal_contract import validate as operational_state
from rec_operational_journal_storage import NAME as CONTRACT, Storage
from rec_operational_local_image_review import review as local_image
from rec_operational_postcheck_integration import review as postcheck
from rec_operational_protected_postcheck import review as protected_postcheck
from rec_operational_replacement_plan import review as replacement_plan
from rec_operational_review_locked import review_locked
from rec_operational_source_measurement import collect
from rec_operational_volume_probe import compare, compatibility, live, quiesced, users
from rec_backup_journal_gate import generation
from rec_backup_receipt_generation import read_archive
from rec_persisted_backup_review import review as backup_review
from rec_pointer_cas_integration import install as install_pointer
from rec_postcheck_readiness_integration import review as readiness
from rec_promotion_evidence_binding import capture
from rec_protected_docker_resources import REC_VOLUME, inspect_resource
from rec_protected_inventory_journal import NAME as BASELINE
from rec_protected_service_inventory import CID
from rec_registry_cli import evidence, exclusive_lock
from rec_registry_reader import Registry, checked_dir, decode, read_private, sha
from rec_rehearsal_orchestrator import Rehearsal
from rec_replacement_runner_fixture import COMMAND
from rec_restore_qualification import verify_evidence
from rec_rollback_approval import PATTERNS as ROLLBACK_PATTERNS, verify as verify_rollback
from rec_rollback_config_cas import install as restore_config
from rec_rollback_pointer_cas import install as restore_pointer
from rec_rollback_postcheck import review as rollback_postcheck
from rec_rollback_preexecution_integration import review as rollback_preexecution
from rec_rollback_terminal_boundary import close as close_rollback
from rec_signed_business_evidence import review as business_evidence
from rec_transaction_journal import Journal, canonical, digest, validate as rehearsal_state
from rec_verifying_boundary import advance as verifying_boundary

ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, StopIteration,
          subprocess.SubprocessError)
COMPOSE = 'compose.rec.approved.json'
ATTEMPT = 'activation-attempt.json'
ROLLBACK_ATTEMPT = 'rollback-attempt.json'
BACKUP_MAX_AGE = 2 * 3600
HEALTH_TIMEOUT = 180


class Refused(ValueError):
    """Fail-closed refusal carrying a fixed, secret-free reason."""


@dataclass(frozen=True)
class Paths:
    registry: Path = Path('/etc/dsig-rec/releases')
    lock: Path = Path('/run/dsig-deployment/global.lock')
    evidence: Path = Path('/etc/dsig-rec/evidence')
    compose: Path = Path('/etc/dsig-rec')
    qualification: Path = Path('/etc/dsig-rec/qualification')
    journal: Path = Path('/var/lib/dsig-rec-transaction/rehearsal')
    operational: Path = Path('/var/lib/dsig-rec-transaction/operational')
    archive: Path = Path('/var/lib/dsig-rec-transaction/archive')
    backups: Path = Path('/var/lib/dsig-rec-transaction/backups')
    # The ledger already in service on REC: its consumed approvals must stay consumed.
    rehearsal_ledger: Path = Path('/etc/dsig-rec/authority/rec-rehearsal-ledger.sqlite3')
    operational_ledger: Path = Path('/etc/dsig-rec/ledgers/rec-operational-ledger.sqlite3')
    revocations: Path = Path('/etc/dsig-rec/revocations')


@dataclass(frozen=True)
class Authorities:
    rehearsal_public: bytes
    rehearsal_pin: str
    operational_public: bytes
    operational_pin: str
    business_public: bytes
    business_pin: str
    revocation_head: str

    def __post_init__(self):
        pins = (self.rehearsal_pin, self.operational_pin, self.business_pin)
        keys = (self.rehearsal_public, self.operational_public, self.business_public)
        if len(set(pins)) != 3 or len(set(keys)) != 3:
            raise ValueError('distinct authorities required')
        for key, pin in zip(keys, pins):
            if type(key) is not bytes or len(key) != 32 or hashlib.sha256(key).hexdigest() != pin:
                raise ValueError('authority mismatch')


def need(condition, reason):
    if not condition:
        raise Refused(reason)


def passed(report, reason):
    need(report.get('status') == 'PASS', reason)
    return report


class Orchestrator:
    def __init__(self, authorities, *, paths=Paths(), owner=0, invoke=command, run=execute,
                 request=probe, clock=time.monotonic, sleep=time.sleep, wall=time.time):
        self.a, self.p, self.owner = authorities, paths, owner
        self.invoke, self.run, self.request = invoke, run, request
        self.clock, self.sleep, self.wall = clock, sleep, wall

    # -- plumbing -------------------------------------------------------------

    @contextmanager
    def session(self):
        with exclusive_lock(self.p.lock, self.owner), Registry(self.p.registry, owner=self.owner) as store, \
                Journal(self.p.journal, self.owner) as log, \
                Storage(self.p.operational, owner=self.owner) as storage:
            fd = os.open(self.p.compose, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                checked_dir(fd, self.owner)
                yield Session(store, log, storage, fd)
            finally:
                os.close(fd)

    def phase(self, name, body):
        result = dict(status='BLOCKED', phase=name, reason=None, environment='REC',
                      container_mutation_attempted=False, data_restore_executed=False,
                      production_authorized=False, automatic_resume=False)
        try:
            body(result)
            result['status'] = 'PASS'
        except BlockingIOError:
            result['reason'] = 'deployment_lock_busy'
        except Refused as error:
            result['reason'] = str(error)
        except ERRORS as error:
            # The class only: messages may carry host paths or inspected values.
            result['reason'] = 'unexpected_' + type(error).__name__
        return result

    def unrevoked(self):
        """The head is recorded off the host, so a truncated list cannot revive a revoked key."""
        pins = dict(rehearsal=self.a.rehearsal_pin, operational=self.a.operational_pin, business=self.a.business_pin)
        passed(revocation_review(self.p.revocations, pins, self.owner, expected_head=self.a.revocation_head),
               'authority_revoked')

    def read(self, fd, name):
        return decode(read_private(fd, name, self.owner))

    def compose_bytes(self, s):
        return read_private(s.fd, COMPOSE, self.owner)

    def baseline(self, s):
        return self.read(s.log.fd, BASELINE)

    def receipt(self, transaction_id):
        fd = os.open(self.p.backups / transaction_id, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            checked_dir(fd, self.owner)
            return self.read(fd, 'receipt.json')
        finally:
            os.close(fd)

    def backup_fresh(self, transaction_id):
        info = os.lstat(self.p.backups / transaction_id / 'archive.dsigbak')
        need(0 <= self.wall() - info.st_mtime <= BACKUP_MAX_AGE, 'backup_not_fresh')

    def qualification(self, record, target, receipt):
        """Digest of the independently produced restore and release-gate documents."""
        fd = os.open(self.p.qualification / record['target'], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            checked_dir(fd, self.owner)
            restore, gate = self.read(fd, 'restore-evidence.json'), self.read(fd, 'release-gate.json')
        finally:
            os.close(fd)
        need(verify_evidence(restore, archive_sha256=receipt['archive_sha256']), 'independent_restore_not_proven')
        need(gate['decision'] == 'GO' and gate['git_commit'] == record['target']
             and gate['image_id'] == target['image_id'] and gate['production_authorized'] is False,
             'release_gate_not_go')
        return digest([restore, gate])

    def operational_inputs(self, s, rehearsal_envelope, envelope):
        record = s.log.read()
        receipt = self.receipt(record['transaction_id'])
        target = s.store.release(record['target'])[0]
        return dict(evidence_root=self.p.evidence, backup_root=self.p.backups,
                    canonical_path=self.p.compose / COMPOSE, expected_head=record['head'], receipt=receipt,
                    rehearsal_envelope=rehearsal_envelope, rehearsal_public=self.a.rehearsal_public,
                    rehearsal_pin=self.a.rehearsal_pin, rehearsal_ledger=self.p.rehearsal_ledger,
                    operational_envelope=envelope, operational_public=self.a.operational_public,
                    operational_pin=self.a.operational_pin,
                    qualification_sha256=self.qualification(record, target, receipt),
                    expected_nonce=envelope['payload']['nonce'], invoke=self.invoke)

    def rec_containers(self):
        ids = self.invoke([DOCKER, 'container', 'ls', '--all', '--quiet', '--no-trunc', '--filter',
                           'label=com.docker.compose.project=dsig-rec']).decode().split()
        need(all(re.fullmatch(CID, i) for i in ids), 'container_inventory')
        return ids

    def position(self, s, record):
        """(SOURCE|TARGET|AMBIGUOUS, container id). Only an unmistakable single container counts."""
        ids = self.rec_containers()
        if len(ids) != 1:
            return 'AMBIGUOUS', None
        obj = inspect(ids[0], self.invoke)
        if (obj['Name'] != '/' + REC or obj['Config']['Labels'].get('com.docker.compose.service') != 'dsig'
                or users(self.invoke) != ids):
            return 'AMBIGUOUS', None
        baseline = self.baseline(s)
        source, target = s.store.release(record['source'])[0], s.store.release(record['target'])[0]
        revision = obj['Config']['Labels'].get('org.opencontainers.image.revision')
        if (obj['Id'] == baseline['source_container_id'] and obj['Image'] == source['image_id']
                and obj['State']['StartedAt'] == baseline['source_started_at'] and obj['State']['Running'] is True):
            return 'SOURCE', ids[0]
        if (obj['Id'] != baseline['source_container_id'] and obj['Image'] == target['image_id']
                and revision == target['git_commit']):
            return 'TARGET', ids[0]
        return 'AMBIGUOUS', None

    def fail(self, s, reason, result):
        """Classify after a failed mutation; an ambiguous state is never rolled back."""
        record = s.storage.read()
        try:
            installed = self.compose_bytes(s)
            known = installed in (s.store.release(record['source'])[1], s.store.release(record['target'])[1])
            where = self.position(s, record)[0]
        except ERRORS:
            known, where = False, 'AMBIGUOUS'
        if not known:
            reason = 'configuration_ambiguous'
        report = record_failure(s.storage, expected_head=record['head'], reason=reason,
                                observation_sha256=digest([where, known]),
                                rollback_review_requested=known and where != 'AMBIGUOUS')
        result['journal_state'] = report.get('state', operational_state(s.storage.read()))
        raise Refused(reason)

    def wait_healthy(self, manifest):
        deadline = self.clock() + HEALTH_TIMEOUT
        while True:
            try:
                return generation(manifest, self.invoke)
            except (ValueError, KeyError, subprocess.SubprocessError):
                if self.clock() >= deadline:
                    raise Refused('readiness_failed')
                self.sleep(2)

    def business(self, envelope, record, release, head, observed):
        self.unrevoked()
        report = business_evidence(envelope, self.a.business_public, trusted_pin=self.a.business_pin,
                                   operational_pin=self.a.operational_pin, rehearsal_pin=self.a.rehearsal_pin,
                                   expected=dict(transaction_id=record['transaction_id'], release_id=release,
                                                 journal_head=head, generation_sha256=digest(list(observed)),
                                                 expected_sha256=digest(envelope['payload']['report'])))
        return passed(report, 'business_evidence_rejected')['evidence_sha256']

    # -- preparation ----------------------------------------------------------

    def prepare(self, target):
        def body(result):
            with self.session() as s:
                need(not os.listdir(s.log.fd) and not os.listdir(s.storage.fd), 'previous_transaction_not_archived')
                pointer, raw = s.store.active()
                # The rollback pointer restoration is byte-exact on the canonical form.
                need(raw == canonical(pointer), 'pointer_not_canonical')
                proofs = evidence(self.p.evidence, target, self.owner)
                bound = passed(capture(s.store, target, *proofs), 'promotion_evidence_rejected')
                source, config = s.store.release(pointer['active_release'])
                passed(preflight(source, config, self.compose_bytes(s), invoke=self.invoke), 'preflight_rejected')
                need(users(self.invoke) == [generation(source, self.invoke)[0]], 'volume_shared')
                for manifest in (source, s.store.release(target)[0]):
                    passed(local_image(manifest, invoke=self.invoke), 'local_image_rejected')
                record = s.log.prepare(source['release_id'], target, bound['binding_sha256'])
                result.update(transaction_id=record['transaction_id'], journal_head=record['head'])
        return self.phase('prepare', body)

    def backup(self):
        def body(result):
            with Journal(self.p.journal, self.owner) as log:
                record = log.read()
            proofs = evidence(self.p.evidence, record['target'], self.owner)
            done = fresh_backup(registry=self.p.registry, lock=self.p.lock, journal=self.p.journal,
                                backup_root=self.p.backups, transaction_id=record['transaction_id'],
                                expected_head=record['head'], qualification=proofs[0], ci=proofs[1],
                                image=proofs[2], canonical_path=self.p.compose / COMPOSE, owner=self.owner,
                                invoke=self.invoke)
            passed(done, 'backup_failed')
            result.update(journal_head=done['journal_head'], archive_sha256=done['receipt']['archive_sha256'])
        return self.phase('backup', body)

    def export_backup(self, destination):
        """Copy the transaction archive under the name expected by the B2 export and restore tools."""
        def body(result):
            with self.session() as s:
                record = s.log.read()
                need(rehearsal_state(record) in ('BACKUP_VERIFIED', 'AUTHORIZED'), 'unexpected_state')
                source = s.store.release(record['source'])[0]
                passed(backup_review(record, self.p.backups, source, expected_head=record['head'],
                                     owner=self.owner), 'backup_rejected')
                data, _ = read_archive(self.p.backups / record['transaction_id'] / 'archive.dsigbak', self.owner)
                need(hashlib.sha256(data).hexdigest() == self.receipt(record['transaction_id'])['archive_sha256'],
                     'backup_rejected')
                # Fernet carries its creation time in clear, authenticated by the key holder later.
                created = int.from_bytes(base64.urlsafe_b64decode(data[:16])[1:9], 'big')
                name = time.strftime('dsig-rec-%Y%m%dT%H%M%SZ.dsigbak', time.gmtime(created))
                fd = os.open(destination, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    checked_dir(fd, self.owner)
                    persist(fd, name, data)
                finally:
                    os.close(fd)
                result.update(archive=name, archive_sha256=hashlib.sha256(data).hexdigest())
        return self.phase('export-backup', body)

    def rehearsal_bindings(self):
        def body(result):
            with self.session() as s:
                record = s.log.read()
                need(rehearsal_state(record) == 'BACKUP_VERIFIED', 'unexpected_state')
                target = s.store.release(record['target'])[0]
                result['bindings'] = dict(
                    transaction_id=record['transaction_id'], source=record['source'], target=record['target'],
                    image_id=target['image_id'], config_sha256=target['configuration_sha256'],
                    backup_sha256=self.receipt(record['transaction_id'])['archive_sha256'],
                    evidence_sha256=record['events'][0]['evidence_sha256'], journal_head=record['head'],
                    nonce=secrets.token_hex(32))
        return self.phase('rehearsal-bindings', body)

    def approve(self, envelope):
        def body(result):
            self.unrevoked()
            with Journal(self.p.journal, self.owner) as log:
                transaction = log.read()['transaction_id']
            rehearsal = Rehearsal(registry=self.p.registry, lock=self.p.lock, journal=self.p.journal,
                                  ledger=self.p.rehearsal_ledger, owner=self.owner)
            record = rehearsal.approve(envelope, self.a.rehearsal_public, approved_pin=self.a.rehearsal_pin,
                                       receipt=self.receipt(transaction), nonce=envelope['payload']['nonce'])
            result.update(journal_head=record['head'])
        return self.phase('approve', body)

    def operational_bindings(self, rehearsal_envelope):
        def body(result):
            with self.session() as s:
                record = s.log.read()
                receipt = self.receipt(record['transaction_id'])
                source, target = s.store.release(record['source'])[0], s.store.release(record['target'])[0]
                passed(backup_review(record, self.p.backups, source, expected_head=record['head'],
                                     owner=self.owner), 'backup_rejected')
                history = review_historical(record, receipt, rehearsal_envelope, self.a.rehearsal_public,
                                            approved_pin=self.a.rehearsal_pin, ledger=self.p.rehearsal_ledger,
                                            target_manifest=target, source_manifest=source,
                                            expected_head=record['head'])
                observed = passed(collect(s.store, s.log, expected_head=record['head'],
                                          canonical_raw=self.compose_bytes(s), invoke=self.invoke), 'source_rejected')
                done = assemble(record, target, receipt, observed, history,
                                qualification_sha256=self.qualification(record, target, receipt),
                                nonce=secrets.token_hex(32))
                result['bindings'] = passed(done, 'bindings_rejected')['bindings']
        return self.phase('operational-bindings', body)

    def authorize(self, rehearsal_envelope, envelope):
        def body(result):
            with self.session() as s:
                self.unrevoked()
                inputs = self.operational_inputs(s, rehearsal_envelope, envelope)
            done = authorize_contract(registry=self.p.registry, lock=self.p.lock, journal=self.p.journal,
                                      operational_directory=self.p.operational,
                                      operational_ledger=self.p.operational_ledger, owner=self.owner, **inputs)
            passed(done, 'authorization_rejected')
            result['journal_head'] = done['journal_head']
        return self.phase('authorize', body)

    # -- activation -----------------------------------------------------------

    def activate(self, rehearsal_envelope, envelope):
        def body(result):
            with self.session() as s:
                self._activate(s, rehearsal_envelope, envelope, result)
        return self.phase('activate', body)

    def _activate(self, s, rehearsal_envelope, envelope, result):
        record = s.storage.read()
        need(operational_state(record) == 'AUTHORIZED', 'unexpected_state')
        need(ATTEMPT not in os.listdir(s.storage.fd), 'activation_already_attempted')
        self.unrevoked()
        inputs = self.operational_inputs(s, rehearsal_envelope, envelope)
        self.backup_fresh(record['transaction_id'])
        checked = passed(review_locked(store=s.store, log=s.log, owner=self.owner, **inputs), 'authorization_rejected')
        bindings = {k: envelope['payload'][k] for k in PATTERNS}
        need(checked['bindings_sha256'] == digest(bindings) == record['events'][0]['evidence_sha256'],
             'authorization_rejected')
        signed = dict(approved_pin=self.a.operational_pin, rehearsal_pin=self.a.rehearsal_pin, expected=bindings)
        source, source_raw = s.store.release(record['source'])
        target, target_raw = s.store.release(record['target'])
        pointer, pointer_raw = s.store.active()
        need(users(self.invoke) == [bindings['source_container_id']], 'volume_shared')
        before = live(bindings['source_container_id'], invoke=self.invoke)
        passed(record_baseline(s.log, s.storage, source, bindings, expected_head=record['head'],
                               invoke=self.invoke), 'baseline_rejected')
        passed(activation_boundary(s.storage, s.log, source, self.p.operational_ledger, envelope,
                                   self.a.operational_public, expected_head=record['head'],
                                   invoke=self.invoke, **signed), 'activation_boundary_rejected')
        record = s.storage.read()
        head = record['head']
        result['journal_state'] = 'ACTIVATING'
        try:
            passed(preexecution(s.storage, s.store, s.fd, self.p.operational_ledger, envelope,
                                self.a.operational_public, expected_head=head, owner=self.owner,
                                invoke=self.invoke, **signed), 'preexecution_rejected')
            plan = passed(replacement_plan(record, source, source_raw, target, target_raw, expected_head=head,
                                           expected_config_sha256=bindings['config_sha256']), 'plan_rejected')
            need(plan['command_plan'] == list(COMMAND), 'plan_rejected')
            # Durable before the first mutation: its presence forbids any replay.
            persist(s.storage.fd, ATTEMPT, canonical(dict(
                schema_version=1, transaction_id=record['transaction_id'], journal_head=head,
                envelope_sha256=hashlib.sha256(sign_bytes(envelope)).hexdigest(),
                pointer=pointer, pointer_sha256=sha(pointer_raw), data=before,
                command_sha256=plan['command_plan_sha256'], production_authorized=False)))
            passed(install_config(s.storage, s.store, s.fd, expected_head=head, expected_source_sha256=sha(source_raw),
                                  expected_target_sha256=sha(target_raw), owner=self.owner), 'configuration_rejected')
            # Last look: signature still valid, nonce consumed, same container, both images pinned.
            passed(activation_authorization(s.storage, self.p.operational_ledger, envelope,
                                            self.a.operational_public, expected_head=head, **signed),
                   'authorization_expired')
            self.unrevoked()
            need(generation(source, self.invoke)[0] == bindings['source_container_id'], 'source_changed')
            passed(local_image(target, invoke=self.invoke), 'local_image_rejected')
            need(self.compose_bytes(s) == target_raw, 'configuration_rejected')
        except ERRORS:
            self.fail(s, 'runtime_failed', result)
        result['container_mutation_attempted'] = True
        outcome = self.run(list(COMMAND))
        result['outcome'] = outcome['outcome']
        if outcome['outcome'] != 'COMPLETED':
            self.fail(s, 'replacement_timeout' if outcome['outcome'] == 'TIMEOUT' else 'runtime_failed', result)
        try:
            observed = self.wait_healthy(target)
        except ERRORS:
            self.fail(s, 'readiness_failed', result)
        entered = verifying_boundary(s.storage, s.store, target_raw, expected_head=head,
                                     source_container_id=bindings['source_container_id'], invoke=self.invoke)
        if entered['status'] != 'PASS':
            self.fail(s, 'readiness_failed', result)
        self._verify(s, result)
        result.update(journal_state='VERIFYING', journal_head=s.storage.read()['head'],
                      release_id=target['release_id'], transaction_id=record['transaction_id'],
                      generation_sha256=digest(list(observed)), business_evidence_required=True)

    def _verify(self, s, result):
        record = s.storage.read()
        target, raw = s.store.release(record['target'])
        baseline = self.baseline(s)
        attempt = self.read(s.storage.fd, ATTEMPT)
        expected = record['events'][2]['evidence_sha256']
        report = postexecution(s.storage, s.store, baseline, raw, expected_head=record['head'],
                               expected_baseline_sha256=expected, expected_pointer_sha256=attempt['pointer_sha256'],
                               invoke=self.invoke)
        if report['status'] != 'PASS':
            kept = protected_postcheck(record, baseline, target, expected_baseline_sha256=expected,
                                       expected_head=record['head'], invoke=self.invoke)
            # A crashed target makes the protected review unmeasurable: that is a runtime failure.
            running = True
            try:
                generation(target, self.invoke)
            except ERRORS:
                running = False
            self.fail(s, 'protected_inventory_changed' if running and kept['status'] != 'PASS' else 'runtime_failed', result)
        try:
            kept = compare(attempt['data'], live(generation(target, self.invoke)[0], invoke=self.invoke))
        except ERRORS:
            kept = False
        if not kept:
            self.fail(s, 'business_validation_failed', result)

    # -- commit ---------------------------------------------------------------

    def commit(self, envelope):
        def body(result):
            with self.session() as s:
                record = s.storage.read()
                need(operational_state(record) == 'VERIFYING', 'unexpected_state')
                pointer, _ = s.store.active()
                need(pointer['active_release'] == record['source'], 'pointer_already_replaced')
                target, raw = s.store.release(record['target'])
                observed = generation(target, self.invoke)
                proof = self.business(envelope, record, record['target'], record['head'], observed)
                self._verify(s, result)
                attempt = self.read(s.storage.fd, ATTEMPT)
                report = passed(postcheck(s.storage, s.store, self.baseline(s), raw, expected_head=record['head'],
                                          expected_baseline_sha256=record['events'][2]['evidence_sha256'],
                                          expected_pointer_sha256=attempt['pointer_sha256'], invoke=self.invoke),
                                'postcheck_rejected')
                need(generation(target, self.invoke) == observed, 'runtime_changed')
                self.business(envelope, record, record['target'], record['head'], observed)
                persisted = passed(install_pointer(s.storage, s.store, report, expected_head=record['head'],
                                                   expected_pointer_sha256=attempt['pointer_sha256'],
                                                   expected_convergence_sha256=report['convergence_sha256']),
                                   'pointer_ambiguous')
                done = passed(close_commit(s.storage, s.store, report, persisted, expected_head=record['head'],
                                           expected_business_sha256=proof), 'commit_not_closed')
                result.update(journal_state='COMMITTED', journal_head=done['journal_head'])
        return self.phase('commit', body)

    def finalize(self, envelope):
        """Explicit closure after an interruption between pointer replacement and COMMITTED."""
        def body(result):
            with self.session() as s:
                record = s.storage.read()
                need(operational_state(record) == 'VERIFYING', 'unexpected_state')
                pointer, pointer_raw = s.store.active()
                need(pointer['active_release'] == record['target'] and pointer['previous_release'] == record['source'],
                     'pointer_not_replaced')
                target, raw = s.store.release(record['target'])
                need(self.compose_bytes(s) == raw, 'configuration_rejected')
                observed = generation(target, self.invoke)
                proof = self.business(envelope, record, record['target'], record['head'], observed)
                runtime = passed(readiness(s.storage, s.store, raw, expected_head=record['head'],
                                           invoke=self.invoke), 'readiness_failed')
                kept = passed(protected_postcheck(record, self.baseline(s), target,
                                                  expected_baseline_sha256=record['events'][2]['evidence_sha256'],
                                                  expected_head=record['head'], invoke=self.invoke),
                              'protected_inventory_changed')
                need(compare(self.read(s.storage.fd, ATTEMPT)['data'], live(observed[0], invoke=self.invoke)),
                     'data_integrity')
                need(s.store.active() == (pointer, pointer_raw) and s.storage.read() == record
                     and generation(target, self.invoke) == observed, 'runtime_changed')
                updated = s.storage.advance(transaction_id=record['transaction_id'], expected_head=record['head'],
                                            state='COMMITTED', evidence_sha256=digest([runtime, kept, proof]))
                result.update(journal_state=operational_state(updated), journal_head=updated['head'])
        return self.phase('finalize', body)

    # -- rollback -------------------------------------------------------------

    def request_rollback(self, reason):
        def body(result):
            with self.session() as s:
                need(operational_state(s.storage.read()) in ('ACTIVATING', 'VERIFYING'), 'unexpected_state')
                try:
                    self.fail(s, reason, result)
                except Refused:
                    need(result.get('journal_state') == 'ROLLBACK_REQUIRED', 'manual_required')
        return self.phase('request-rollback', body)

    def _rollback_bindings(self, s, record, container_id):
        source, source_raw = s.store.release(record['source'])
        target, target_raw = s.store.release(record['target'])
        return dict(transaction_id=record['transaction_id'], source=record['source'], target=record['target'],
                    source_image_id=source['image_id'], target_image_id=target['image_id'],
                    journal_head=record['head'], container_id=container_id,
                    source_config_sha256=sha(source_raw), target_config_sha256=sha(target_raw),
                    volume_sha256=digest(inspect_resource('volume', REC_VOLUME, self.invoke)))

    def rollback_bindings(self):
        def body(result):
            with self.session() as s:
                record = s.storage.read()
                need(operational_state(record) == 'ROLLBACK_REQUIRED', 'unexpected_state')
                where, cid = self.position(s, record)
                need(where != 'AMBIGUOUS', 'runtime_ambiguous')
                result.update(runtime_position=where,
                              bindings=dict(self._rollback_bindings(s, record, cid), nonce=secrets.token_hex(32)))
        return self.phase('rollback-bindings', body)

    def rollback(self, envelope):
        def body(result):
            with self.session() as s:
                self._rollback(s, envelope, result)
        return self.phase('rollback', body)

    def _rollback(self, s, envelope, result):
        record = s.storage.read()
        head = record['head']
        need(operational_state(record) == 'ROLLBACK_REQUIRED', 'unexpected_state')
        need(ROLLBACK_ATTEMPT not in os.listdir(s.storage.fd), 'rollback_already_attempted')
        where, cid = self.position(s, record)
        need(where != 'AMBIGUOUS', 'runtime_ambiguous')
        source, source_raw = s.store.release(record['source'])
        target, target_raw = s.store.release(record['target'])
        nonce = envelope['payload']['nonce']

        def authorized():
            self.unrevoked()
            expected = dict(self._rollback_bindings(s, record, cid), nonce=nonce)
            return verify_rollback(envelope, self.a.operational_public, approved_pin=self.a.operational_pin,
                                   rehearsal_pin=self.a.rehearsal_pin, expected=expected)['status'] == 'PASS'
        need(set(envelope['payload']) >= set(ROLLBACK_PATTERNS) and authorized(), 'rollback_not_authorized')
        passed(local_image(source, invoke=self.invoke), 'local_image_rejected')
        need(self.compose_bytes(s) in (source_raw, target_raw), 'configuration_ambiguous')
        persist(s.storage.fd, ROLLBACK_ATTEMPT, canonical(dict(
            schema_version=1, transaction_id=record['transaction_id'], journal_head=head, position=where,
            envelope_sha256=hashlib.sha256(sign_bytes(envelope)).hexdigest(), production_authorized=False)))
        try:
            if where == 'TARGET':
                result['container_mutation_attempted'] = True
                need(self.run(stop_command(cid))['outcome'] == 'COMPLETED', 'stop_ambiguous')
                need(quiesced(cid, invoke=self.invoke), 'writes_not_quiesced')
                tested = passed(compatibility(source['image_id'], invoke=self.invoke), 'data_incompatible')
                # An unreadable or shrunken volume must reach a human, not an older image.
                need(compare(self.read(s.storage.fd, ATTEMPT)['data'], tested['data']), 'data_integrity')
                need(quiesced(cid, invoke=self.invoke) and authorized(), 'rollback_not_authorized')
                if self.compose_bytes(s) == target_raw:
                    passed(rollback_preexecution(s.storage, s.store, s.fd, expected_head=head,
                                                 expected_container_id=cid, owner=self.owner, invoke=self.invoke),
                           'rollback_preexecution_rejected')
            if self.compose_bytes(s) == target_raw:
                passed(restore_config(s.storage, s.store, s.fd, expected_head=head,
                                      expected_source_sha256=sha(source_raw), expected_target_sha256=sha(target_raw),
                                      owner=self.owner), 'configuration_ambiguous')
            need(self.compose_bytes(s) == source_raw, 'configuration_ambiguous')
            if where == 'TARGET':
                result['outcome'] = self.run(list(COMMAND))['outcome']
                need(result['outcome'] == 'COMPLETED', 'replacement_ambiguous')
            observed = self.wait_healthy(source)
            baseline = self.baseline(s)
            attempt = self.read(s.storage.fd, ATTEMPT) if ATTEMPT in os.listdir(s.storage.fd) else None
            report = passed(rollback_postcheck(record, source, source_raw, self.compose_bytes(s), baseline,
                                               expected_head=head,
                                               expected_baseline_sha256=record['events'][2]['evidence_sha256'],
                                               invoke=self.invoke), 'rollback_postcheck_rejected')
            pointer, pointer_raw = s.store.active()
            original = attempt['pointer'] if attempt else pointer
            passed(restore_pointer(s.storage, s.store, canonical(original), report, expected_head=head,
                                   expected_original_sha256=sha(canonical(original)),
                                   expected_current_sha256=sha(pointer_raw)), 'pointer_ambiguous')
            after = live(observed[0], invoke=self.invoke)
            need(attempt is None or compare(attempt['data'], after), 'data_integrity')
            passed(http_readiness(source, expected_generation_sha256=digest(list(observed)),
                                  invoke=self.invoke, request=self.request), 'readiness_failed')
            result.update(journal_state='ROLLBACK_REQUIRED', journal_head=head, release_id=source['release_id'],
                          transaction_id=record['transaction_id'], generation_sha256=digest(list(observed)),
                          business_evidence_required=True)
        except ERRORS as error:
            updated = s.storage.advance(transaction_id=record['transaction_id'], expected_head=head,
                                        state='MANUAL_REQUIRED', evidence_sha256=digest([type(error).__name__, where]))
            result['journal_state'] = operational_state(updated)
            raise

    def close_rollback(self, envelope):
        def body(result):
            with self.session() as s:
                record = s.storage.read()
                need(operational_state(record) == 'ROLLBACK_REQUIRED', 'unexpected_state')
                need(ROLLBACK_ATTEMPT in os.listdir(s.storage.fd), 'rollback_not_executed')
                source = s.store.release(record['source'])[0]
                observed = generation(source, self.invoke)
                proof = self.business(envelope, record, record['source'], record['head'], observed)
                done = passed(close_rollback(s.storage, s.store, s.fd, self.baseline(s), expected_head=record['head'],
                                             expected_baseline_sha256=record['events'][2]['evidence_sha256'],
                                             expected_business_sha256=proof,
                                             expected_pointer_sha256=sha(s.store.active()[1]), owner=self.owner,
                                             invoke=self.invoke), 'rollback_not_closed')
                result.update(journal_state='ROLLED_BACK', journal_head=done['journal_head'])
        return self.phase('close-rollback', body)

    # -- housekeeping ---------------------------------------------------------

    def manual(self):
        """Operator declares an interrupted attempt unrecoverable by this tool."""
        def body(result):
            with self.session() as s:
                record = s.storage.read()
                need(operational_state(record) in ('ACTIVATING', 'VERIFYING', 'ROLLBACK_REQUIRED'), 'unexpected_state')
                updated = s.storage.advance(transaction_id=record['transaction_id'], expected_head=record['head'],
                                            state='MANUAL_REQUIRED', evidence_sha256=digest('operator'))
                result['journal_state'] = operational_state(updated)
        return self.phase('manual', body)

    def abort(self):
        """Close a transaction that has not reached ACTIVATING. Consumed approvals stay consumed."""
        def body(result):
            with self.session() as s:
                names = os.listdir(s.storage.fd)
                need(ATTEMPT not in names, 'activation_already_attempted')
                proof = digest('operator-abort')
                if CONTRACT in names:
                    record = s.storage.read()
                    need(operational_state(record) in ('PREPARED', 'AUTHORIZED'), 'unexpected_state')
                    s.storage.advance(transaction_id=record['transaction_id'], expected_head=record['head'],
                                      state='ABORTED', evidence_sha256=proof)
                record = s.log.read()
                s.log.advance(record['transaction_id'], record['head'], 'ABORTED', proof)
                result['journal_state'] = 'ABORTED'
        return self.phase('abort', body)

    def archive(self):
        """Move a closed transaction aside, intact. MANUAL_REQUIRED needs a proven consistent runtime."""
        def body(result):
            with self.session() as s:
                record = s.log.read()
                names = os.listdir(s.storage.fd)
                state = operational_state(s.storage.read()) if CONTRACT in names else rehearsal_state(record)
                need(state in ('COMMITTED', 'ROLLED_BACK', 'ABORTED', 'MANUAL_REQUIRED'), 'transaction_open')
                if state == 'MANUAL_REQUIRED':
                    manifest, raw = s.store.release(s.store.active()[0]['active_release'])
                    passed(preflight(manifest, raw, self.compose_bytes(s), invoke=self.invoke), 'runtime_inconsistent')
                destination = self.p.archive / record['transaction_id']
                os.mkdir(destination, 0o700)
                for path in (self.p.journal, self.p.operational):
                    os.rename(path, destination / path.name)
                    os.mkdir(path, 0o700)
                for path in (destination, self.p.archive, self.p.journal.parent):
                    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                    try:
                        os.fsync(fd)
                    finally:
                        os.close(fd)
                result.update(archived_state=state, transaction_id=record['transaction_id'])
        return self.phase('archive', body)

    def status(self):
        def body(result):
            with self.session() as s:
                names, rehearsal = os.listdir(s.storage.fd), os.listdir(s.log.fd)
                pointer = s.store.active()[0]
                result.update(active_release=pointer['active_release'], previous_release=pointer['previous_release'],
                              transaction=None, activation_attempted=ATTEMPT in names,
                              rollback_attempted=ROLLBACK_ATTEMPT in names)
                if not rehearsal:
                    return
                record = s.log.read()
                result.update(transaction=record['transaction_id'], source=record['source'], target=record['target'],
                              rehearsal_state=rehearsal_state(record))
                if CONTRACT in names:
                    contract = s.storage.read()
                    result.update(journal_state=operational_state(contract), journal_head=contract['head'])
                    if BASELINE in rehearsal:
                        result['runtime_position'] = self.position(s, contract)[0]
        return self.phase('status', body)


@dataclass(frozen=True)
class Session:
    store: Registry
    log: Journal
    storage: Storage
    fd: int


def check_layout(paths=Paths(), owner=0):
    """Directories must exist beforehand; this module never provisions or resets state."""
    for field in fields(paths):
        path = getattr(paths, field.name)
        path = path.parent if path.suffix in ('.sqlite3', '.lock') else path
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            checked_dir(fd, owner)
        finally:
            os.close(fd)
