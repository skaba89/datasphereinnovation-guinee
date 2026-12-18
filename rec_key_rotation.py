"""Operator-driven rotation of DSIG_BACKUP_KEY on REC: same release, same image, same volume.

Puts in service a registry prepared by rec_key_generation. Every phase is a separate explicit call
holding the global lock; nothing is resumed, retried or rolled back automatically.

The journal lives in the directory of the image transaction journal, under its own name: while it
is there, no image transaction and no new key generation can be prepared.

Three things move, and each one is always exactly "source" or "target": the installed Compose file
(atomic replace), the registry (atomic exchange of two directories) and the single container (key
found in its environment). Anything else stops for a human. No key appears in a result or an error.
"""
import contextlib
import copy
import ctypes
import http.client
import os
import re
import secrets
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

import rec_key_generation as generations
from rec_authority_revocation import review as revocation_review
from rec_backup_journal_gate import generation as healthy_runtime
from rec_backup_receipt_generation import read_archive
from rec_backup_source_provenance import capture
from rec_candidate_admission import directory, exists, rename_new
from rec_config_revision import KEY
from rec_failure_boundary import REASONS
from rec_fresh_backup_journal import persist
from rec_key_rotation_approval import ACTIVATE, PATTERNS, ROLLBACK, verify as verify_approval
from rec_live_preflight import DOCKER, REC, command, inspect, preflight
from rec_operational_executor import execute
from rec_operational_http_readiness import probe, review as http_readiness
from rec_operational_local_image_review import review as local_image
from rec_operational_volume_probe import compare as data_kept, live, users
from rec_private_atomic_replace import replace
from rec_protected_docker_resources import REC_VOLUME, compare as resources_kept, inspect_resource, \
    snapshot as resources
from rec_protected_service_inventory import CID, compare as services_kept, snapshot as services
from rec_registry_cli import exclusive_lock
from rec_registry_reader import Registry, decode, read_private, sha
from rec_replacement_runner_fixture import COMMAND
from rec_signed_business_evidence import review as business_evidence
from rec_transaction_journal import canonical, digest

COMPOSE = generations.COMPOSE
NAME = 'key-rotation.json'
ATTEMPT = 'key-rotation-attempt.json'
BACKUP_MAX_AGE = 2 * 3600
HEALTH_TIMEOUT = 180
TRANSITIONS = {
    'PREPARED': {'ACTIVATING', 'ABORTED'},
    'ACTIVATING': {'VERIFYING', 'ROLLBACK_REQUIRED', 'MANUAL_REQUIRED'},
    'VERIFYING': {'COMMITTED', 'ROLLBACK_REQUIRED', 'MANUAL_REQUIRED'},
    'ROLLBACK_REQUIRED': {'ROLLING_BACK', 'MANUAL_REQUIRED'},
    'ROLLING_BACK': {'ROLLED_BACK', 'MANUAL_REQUIRED'},
    'COMMITTED': set(), 'ROLLED_BACK': set(), 'ABORTED': set(), 'MANUAL_REQUIRED': set()}
IDENTITY = dict(transaction_id=r'[0-9a-f]{32}', release_id=r'[0-9a-f]{40}', image_id=r'sha256:[0-9a-f]{64}',
                revision_id=r'[0-9a-f]{64}', source_config_sha256=r'[0-9a-f]{64}',
                target_config_sha256=r'[0-9a-f]{64}', backup_sha256=r'[0-9a-f]{64}')
ERRORS = (*generations.ERRORS, StopIteration, subprocess.SubprocessError, http.client.HTTPException)
Refused, need = generations.Refused, generations.need


@dataclass(frozen=True)
class Paths(generations.Paths):
    journal: Path = Path('/var/lib/dsig-rec-transaction/rehearsal')
    archive: Path = Path('/var/lib/dsig-rec-transaction/archive')
    backups: Path = Path('/var/lib/dsig-rec-transaction/backups')
    revocations: Path = Path('/etc/dsig-rec/revocations')


def exchange(first, second, *, first_fd, second_fd):
    """Atomically swap two existing directories (RENAME_EXCHANGE)."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renameat2(first_fd, os.fsencode(first), second_fd, os.fsencode(second), 2) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))
    os.fsync(first_fd)
    os.fsync(second_fd)


# -- journal ------------------------------------------------------------------

def state_of(record):
    need(type(record) is dict and set(record) == {'schema_version', 'environment', 'mode', 'key_generation', 'events',
                                                  'head', 'production_authorized', *IDENTITY}, 'journal_schema')
    need(type(record['schema_version']) is int and record['schema_version'] == 1 and record['environment'] == 'REC'
         and record['mode'] == 'key_rotation' and record['production_authorized'] is False
         and type(record['key_generation']) is int and 1 <= record['key_generation'] < 10**6
         and all(type(record[k]) is str and re.fullmatch(v, record[k]) for k, v in IDENTITY.items())
         and record['source_config_sha256'] != record['target_config_sha256'], 'journal_identity')
    previous, state = digest({k: v for k, v in record.items() if k not in ('events', 'head')}), None
    need(type(record['events']) is list and 1 <= len(record['events']) <= 8, 'journal_events')
    for number, event in enumerate(record['events']):
        need(type(event) is dict and set(event) == {'sequence', 'state', 'evidence_sha256', 'previous', 'hash'}
             and type(event['sequence']) is int and event['sequence'] == number and event['previous'] == previous
             and type(event['evidence_sha256']) is str and re.fullmatch(r'[0-9a-f]{64}', event['evidence_sha256'])
             and event['state'] in ({'PREPARED'} if state is None else TRANSITIONS[state])
             and event['hash'] == digest({k: v for k, v in event.items() if k != 'hash'}), 'journal_event')
        previous, state = event['hash'], event['state']
    need(record['head'] == previous, 'journal_head')
    return state


def appended(record, state, evidence):
    record = copy.deepcopy(record)
    event = dict(sequence=len(record['events']), state=state, evidence_sha256=evidence, previous=record['head'])
    event['hash'] = digest(event)
    record['events'].append(event)
    record['head'] = event['hash']
    state_of(record)
    return record


class Session:
    """Open descriptors under the global lock. The registry is reopened by path: it can be exchanged."""

    def __init__(self, paths, owner, compose, root, journal):
        self.p, self.owner, self.compose, self.root, self.journal = paths, owner, compose, root, journal

    def read(self):
        record = decode(read_private(self.journal, NAME, self.owner))
        state_of(record)
        return record

    def advance(self, expected, state, evidence):
        need(self.read() == expected, 'stale_journal')
        record, temporary = appended(expected, state, evidence), '.key-rotation-' + secrets.token_hex(16)
        try:
            persist(self.journal, temporary, canonical(record))
            os.replace(temporary, NAME, src_dir_fd=self.journal, dst_dir_fd=self.journal)
            os.fsync(self.journal)
        finally:
            if exists(self.journal, temporary):
                os.unlink(temporary, dir_fd=self.journal)
        return record

    def attempt(self):
        return decode(read_private(self.journal, ATTEMPT, self.owner))

    def installed(self):
        return read_private(self.compose, COMPOSE, self.owner)

    def prepared_name(self, record):
        return 'gen-%06d' % record['key_generation']

    def release(self, path):
        with Registry(path, owner=self.owner) as store:
            return store.release(store.active()[0]['active_release'])

    def sides(self, record):
        """((manifest, config) source, (manifest, config) target, 'SOURCE'|'TARGET' registry in service)."""
        found = {}
        for where, path in (('service', self.p.registry),
                            ('prepared', self.p.generations / self.prepared_name(record) / 'releases')):
            manifest, config = self.release(path)
            need(manifest['release_id'] == record['release_id'] and manifest['image_id'] == record['image_id'],
                 'registry_ambiguous')
            found[sha(config)] = (where, (manifest, config))
        need(set(found) == {record['source_config_sha256'], record['target_config_sha256']}, 'registry_ambiguous')
        source, target = found[record['source_config_sha256']], found[record['target_config_sha256']]
        return source[1], target[1], 'SOURCE' if source[0] == 'service' else 'TARGET'


class Rotation:
    def __init__(self, authorities, *, paths=Paths(), owner=0, invoke=command, run=execute, request=probe,
                 clock=time.monotonic, sleep=time.sleep, wall=time.time):
        self.a, self.p, self.owner = authorities, paths, owner
        self.invoke, self.run, self.request = invoke, run, request
        self.clock, self.sleep, self.wall = clock, sleep, wall

    # -- plumbing -------------------------------------------------------------

    @contextlib.contextmanager
    def session(self):
        with exclusive_lock(self.p.lock, self.owner), directory(self.p.compose, self.owner) as compose, \
                directory(self.p.generations, self.owner) as root, directory(self.p.journal, self.owner) as journal:
            yield Session(self.p, self.owner, compose, root, journal)

    def phase(self, name, body):
        result = dict(status='BLOCKED', phase=name, reason=None, environment='REC', container_mutation_attempted=False,
                      data_restore_executed=False, automatic_resume=False, production_authorized=False)
        try:
            with self.session() as s:
                body(s, result)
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
        pins = dict(rehearsal=self.a.rehearsal_pin, operational=self.a.operational_pin, business=self.a.business_pin)
        need(revocation_review(self.p.revocations, pins, self.owner, expected_head=self.a.revocation_head)['status']
             == 'PASS', 'authority_revoked')

    def in_state(self, s, *states):
        record = s.read()
        need(state_of(record) in states, 'unexpected_state')
        return record

    def container(self, record, source, target):
        """('SOURCE'|'TARGET', id) of the only REC container, whatever its run state; refused otherwise."""
        ids = self.invoke([DOCKER, 'container', 'ls', '--all', '--quiet', '--no-trunc', '--filter',
                           'label=com.docker.compose.project=dsig-rec']).decode().split()
        need(len(ids) == 1 and re.fullmatch(CID, ids[0]) and users(self.invoke) == ids, 'runtime_ambiguous')
        found = inspect(ids[0], self.invoke)
        keys = [v.split('=', 1)[1] for v in found['Config']['Env'] if v.startswith(KEY + '=')]
        known = {generations.backup_key(source): 'SOURCE', generations.backup_key(target): 'TARGET'}
        need(found['Id'] == ids[0] and found['Name'] == '/' + REC and found['Image'] == record['image_id']
             and len(keys) == 1 and keys[0] in known, 'runtime_ambiguous')
        return known[keys[0]], ids[0]

    def position(self, s, record):
        source, target, registry = s.sides(record)
        installed = s.installed()
        need(installed in (source[1], target[1]), 'configuration_ambiguous')
        runtime, cid = self.container(record, source[1], target[1])
        return dict(registry=registry, configuration='SOURCE' if installed == source[1] else 'TARGET',
                    runtime=runtime), cid

    def fail(self, s, reason, result):
        """Classify after a failed mutation. An ambiguous state is never offered for rollback."""
        record = s.read()
        try:
            position = self.position(s, record)[0]
        except ERRORS:
            position = None
        state = 'ROLLBACK_REQUIRED' if position else 'MANUAL_REQUIRED'
        s.advance(record, state, digest([reason, position]))
        result.update(journal_state=state, position=position)
        raise Refused(reason)

    def wait_healthy(self, manifest):
        deadline = self.clock() + HEALTH_TIMEOUT
        while True:
            try:
                return healthy_runtime(manifest, self.invoke)
            except (ValueError, KeyError, subprocess.SubprocessError):
                need(self.clock() < deadline, 'readiness_failed')
                self.sleep(2)

    def measured(self, record, cid, purpose):
        values = dict({k: record[k] for k in ('transaction_id', 'release_id', 'image_id', 'source_config_sha256',
                                              'target_config_sha256')},
                      key_generation='%06d' % record['key_generation'], journal_head=record['head'], container_id=cid,
                      volume_sha256=digest(inspect_resource('volume', REC_VOLUME, self.invoke)))
        if purpose == ACTIVATE:
            values.update(revision_id=record['revision_id'], backup_sha256=record['backup_sha256'],
                          runtime_sha256=digest([cid, inspect(cid, self.invoke)['State']['StartedAt']]))
        need(set(values) == set(PATTERNS[purpose]) - {'nonce'}, 'bindings')
        return values

    def authorized(self, envelope, record, cid, purpose):
        self.unrevoked()
        need(verify_approval(envelope, self.a.operational_public, purpose=purpose,
                             approved_pin=self.a.operational_pin,
                             other_pins=(self.a.rehearsal_pin, self.a.business_pin),
                             expected=self.measured(record, cid, purpose))['status'] == 'PASS', 'not_authorized')

    def ready_source(self, s, manifest, config):
        """The runtime is exactly the approved source, healthy and alone on its volume."""
        need(preflight(manifest, config, s.installed(), invoke=self.invoke)['status'] == 'PASS', 'preflight_rejected')
        need(local_image(manifest, invoke=self.invoke)['status'] == 'PASS', 'local_image_rejected')
        before = healthy_runtime(manifest, self.invoke)
        need(users(self.invoke) == [before[0]], 'volume_shared')
        return before

    def settled(self, s, record, side, *, previous, neighbours=True):
        """Registry, file, container, data and neighbours all agree on one side.

        ``neighbours=False`` is for ``commit`` only: it changes no container, so containers of other
        applications on the shared host may have been redeployed since the activation without any
        link to this transaction. The REC itself (identity, data volume, network membership, data,
        readiness) is still checked; the full neighbour comparison stays mandatory wherever a
        container is replaced (activate, rollback).
        """
        attempt = s.attempt()
        source, target, _ = s.sides(record)
        manifest, config = source if side == 'SOURCE' else target
        position, cid = self.position(s, record)
        need(set(position.values()) == {side}, 'position_differs')
        observed = healthy_runtime(manifest, self.invoke)
        need(observed[0] == cid, 'runtime_changed')
        need(preflight(manifest, config, s.installed(), invoke=self.invoke)['status'] == 'PASS', 'runtime_failed')
        if not neighbours:
            need(previous != cid, 'runtime_changed')
            # Both snapshots refuse a REC that is absent, duplicated or off its two approved networks.
            need(services(cid, invoke=self.invoke)['rec_id'] == cid, 'protected_inventory_changed')
            after = resources(cid, invoke=self.invoke)
            before = attempt['resources']['volumes']
            need(after['rec_id'] == cid and REC_VOLUME in before
                 and after['volumes'].get(REC_VOLUME) == before[REC_VOLUME], 'protected_inventory_changed')
            need(data_kept(attempt['data'], live(cid, invoke=self.invoke)), 'data_integrity')
            need(http_readiness(manifest, expected_generation_sha256=digest(list(observed)), invoke=self.invoke,
                                request=self.request)['status'] == 'PASS', 'readiness_failed')
            return observed
        for kept, taken, name in ((services_kept, services, 'services'), (resources_kept, resources, 'resources')):
            before = attempt[name]
            after = taken(cid, invoke=self.invoke)
            if previous == cid:
                need(before == after, 'protected_inventory_changed')
            else:
                need(kept(before, after, expected_old=previous, expected_new=cid)['status'] == 'PASS',
                     'protected_inventory_changed')
        need(data_kept(attempt['data'], live(cid, invoke=self.invoke)), 'data_integrity')
        need(http_readiness(manifest, expected_generation_sha256=digest(list(observed)), invoke=self.invoke,
                            request=self.request)['status'] == 'PASS', 'readiness_failed')
        return observed

    # -- preparation ----------------------------------------------------------

    def prepare(self, generation, anchor, revision_id):
        """Record the transaction with a fresh archive, verified inside the source container."""
        def body(s, result):
            generations.no_open_transaction(self.p, self.owner)
            with Registry(self.p.registry, owner=self.owner) as store:
                source, found = generations.inspect(store, s.compose, s.root, generation, anchor=anchor,
                                                    revision_id=revision_id, paths=self.p, owner=self.owner)
            active = source[0]['active_release']
            manifest, config = source[2][active]
            before = self.ready_source(s, manifest, config)
            archive, proof = capture(manifest, invoke=self.invoke)
            need(proof['status'] == 'PASS' and proof['restore_verified'] is True
                 and (proof['container_id'], proof['started_at']) == before
                 and proof['archive_sha256'] == sha(archive), 'backup_failed')
            need(self.ready_source(s, manifest, config) == before, 'runtime_changed')
            record = dict(schema_version=1, environment='REC', mode='key_rotation', production_authorized=False,
                          transaction_id=secrets.token_hex(16), release_id=active, image_id=manifest['image_id'],
                          key_generation=generation, revision_id=revision_id, source_config_sha256=anchor,
                          target_config_sha256=sha(found[2][active][1]), backup_sha256=sha(archive))
            record.update(head=digest(record), events=[])
            record = appended(record, 'PREPARED', digest(proof))
            with directory(self.p.backups, self.owner) as backups:
                os.mkdir(record['transaction_id'], 0o700, dir_fd=backups)
                os.fsync(backups)
            with directory(self.p.backups / record['transaction_id'], self.owner) as fd:
                persist(fd, 'archive.dsigbak', archive)
                persist(fd, 'provenance.json', canonical(proof))
            # Create-only and last: without it, the archive above is an inert leftover.
            persist(s.journal, NAME, canonical(record))
            result.update(transaction_id=record['transaction_id'], journal_head=record['head'],
                          backup_sha256=record['backup_sha256'])
        return self.phase('prepare', body)

    def bindings(self):
        def body(s, result):
            record = self.in_state(s, 'PREPARED')
            position, cid = self.position(s, record)
            need(set(position.values()) == {'SOURCE'}, 'position_differs')
            result['bindings'] = dict(self.measured(record, cid, ACTIVATE), nonce=secrets.token_hex(32))
        return self.phase('bindings', body)

    # -- activation -----------------------------------------------------------

    def activate(self, envelope):
        def body(s, result):
            record = self.in_state(s, 'PREPARED')
            need(ATTEMPT not in os.listdir(s.journal), 'activation_already_attempted')
            with Registry(self.p.registry, owner=self.owner) as store:
                found = generations.inspect(store, s.compose, s.root, record['key_generation'],
                                            anchor=record['source_config_sha256'], revision_id=record['revision_id'],
                                            paths=self.p, owner=self.owner)[1]
            source, target, registry = s.sides(record)
            need(registry == 'SOURCE' and found[2][record['release_id']] == target, 'position_differs')
            path = self.p.backups / record['transaction_id']
            with directory(path, self.owner):
                need(sha(read_archive(path / 'archive.dsigbak', self.owner)[0]) == record['backup_sha256'],
                     'backup_rejected')
            need(0 <= self.wall() - os.lstat(path / 'archive.dsigbak').st_mtime <= BACKUP_MAX_AGE, 'backup_not_fresh')
            cid = self.ready_source(s, *source)[0]
            self.authorized(envelope, record, cid, ACTIVATE)
            attempt = dict(schema_version=1, transaction_id=record['transaction_id'], journal_head=record['head'],
                           container_id=cid, envelope_sha256=digest(envelope), data=live(cid, invoke=self.invoke),
                           services=services(cid, invoke=self.invoke), resources=resources(cid, invoke=self.invoke),
                           production_authorized=False)
            # Last look before anything durable: a slow measurement must not outlive the signature.
            self.authorized(envelope, record, cid, ACTIVATE)
            # Durable before the first mutation: its presence, and the new journal head, forbid any replay.
            persist(s.journal, ATTEMPT, canonical(attempt))
            record = s.advance(record, 'ACTIVATING', digest(attempt))
            result['journal_state'] = 'ACTIVATING'
            try:
                replace(s.compose, COMPOSE, target[1], expected_sha256=record['source_config_sha256'],
                        owner=self.owner)
                self.swap(s, record)
                need(self.position(s, record)[0]
                     == dict(registry='TARGET', configuration='TARGET', runtime='SOURCE'), 'position_differs')
                self.unrevoked()
                need(local_image(target[0], invoke=self.invoke)['status'] == 'PASS', 'local_image_rejected')
            except ERRORS:
                self.fail(s, 'configuration_ambiguous', result)
            result['container_mutation_attempted'] = True
            result['outcome'] = self.run(list(COMMAND))['outcome']
            if result['outcome'] != 'COMPLETED':
                self.fail(s, 'replacement_timeout' if result['outcome'] == 'TIMEOUT' else 'runtime_failed', result)
            try:
                self.wait_healthy(target[0])
                observed = self.settled(s, record, 'TARGET', previous=cid)
            except ERRORS as error:
                known = str(error) in ('data_integrity', 'protected_inventory_changed', 'readiness_failed')
                self.fail(s, str(error) if isinstance(error, Refused) and known else 'runtime_failed', result)
            record = s.advance(record, 'VERIFYING', digest(list(observed)))
            result.update(journal_state='VERIFYING', journal_head=record['head'], release_id=record['release_id'],
                          transaction_id=record['transaction_id'], generation_sha256=digest(list(observed)),
                          business_evidence_required=True)
        return self.phase('activate', body)

    def swap(self, s, record):
        prepared = self.p.generations / s.prepared_name(record)
        with directory(self.p.registry.parent, self.owner) as parent, directory(prepared, self.owner) as fd:
            exchange(self.p.registry.name, 'releases', first_fd=parent, second_fd=fd)

    # -- commit ---------------------------------------------------------------

    def commit(self, envelope):
        """Closed only once the running container has produced an archive the old key cannot open."""
        def body(s, result):
            record = self.in_state(s, 'VERIFYING')
            observed = self.settled(s, record, 'TARGET', previous=s.attempt()['container_id'], neighbours=False)
            self.business(envelope, record, observed)
            source, target, _ = s.sides(record)
            archive, proof = capture(target[0], invoke=self.invoke)
            need(proof['status'] == 'PASS' and proof['restore_verified'] is True
                 and (proof['container_id'], proof['started_at']) == observed
                 and proof['archive_sha256'] == sha(archive), 'backup_failed')
            need(opens(archive, target[1]) and not opens(archive, source[1]), 'archive_under_unexpected_key')
            with directory(self.p.backups / record['transaction_id'], self.owner) as fd:
                name = 'new-key-%s.dsigbak' % secrets.token_hex(8)
                persist(fd, name, archive)
            need(self.settled(s, record, 'TARGET', previous=s.attempt()['container_id'], neighbours=False) == observed,
                 'runtime_changed')
            evidence = self.business(envelope, record, observed)
            record = s.advance(record, 'COMMITTED', digest([evidence, proof]))
            result.update(journal_state='COMMITTED', journal_head=record['head'], archive=name,
                          archive_sha256=sha(archive))
        return self.phase('commit', body)

    def business(self, envelope, record, observed):
        self.unrevoked()
        report = business_evidence(envelope, self.a.business_public, trusted_pin=self.a.business_pin,
                                   operational_pin=self.a.operational_pin, rehearsal_pin=self.a.rehearsal_pin,
                                   expected=dict(transaction_id=record['transaction_id'],
                                                 release_id=record['release_id'], journal_head=record['head'],
                                                 generation_sha256=digest(list(observed)),
                                                 expected_sha256=digest(envelope['payload']['report'])))
        need(report['status'] == 'PASS', 'business_evidence_rejected')
        return report['evidence_sha256']

    # -- rollback -------------------------------------------------------------

    def request_rollback(self, reason):
        def body(s, result):
            need(reason in REASONS, 'unknown_reason')
            self.in_state(s, 'ACTIVATING', 'VERIFYING')
            try:
                self.fail(s, reason, result)
            except Refused:
                need(result['journal_state'] == 'ROLLBACK_REQUIRED', 'manual_required')
        return self.phase('request-rollback', body)

    def rollback_bindings(self):
        def body(s, result):
            record = self.in_state(s, 'ROLLBACK_REQUIRED')
            position, cid = self.position(s, record)
            result.update(position=position,
                          bindings=dict(self.measured(record, cid, ROLLBACK), nonce=secrets.token_hex(32)))
        return self.phase('rollback-bindings', body)

    def rollback(self, envelope):
        """Back to the source registry, file and key. One attempt; the data volume is never touched."""
        def body(s, result):
            record = self.in_state(s, 'ROLLBACK_REQUIRED')
            position, cid = self.position(s, record)
            source, _, _ = s.sides(record)
            self.authorized(envelope, record, cid, ROLLBACK)
            need(local_image(source[0], invoke=self.invoke)['status'] == 'PASS', 'local_image_rejected')
            record = s.advance(record, 'ROLLING_BACK', digest(envelope))
            result['journal_state'] = 'ROLLING_BACK'
            try:
                if position['configuration'] == 'TARGET':
                    replace(s.compose, COMPOSE, source[1], expected_sha256=record['target_config_sha256'],
                            owner=self.owner)
                if position['registry'] == 'TARGET':
                    self.swap(s, record)
                after = self.position(s, record)
                need(after == (dict(registry='SOURCE', configuration='SOURCE', runtime=position['runtime']), cid),
                     'position_differs')
                if position['runtime'] == 'TARGET':
                    result['container_mutation_attempted'] = True
                    result['outcome'] = self.run(list(COMMAND))['outcome']
                    need(result['outcome'] == 'COMPLETED', 'replacement_ambiguous')
                self.wait_healthy(source[0])
                observed = self.settled(s, record, 'SOURCE', previous=s.attempt()['container_id'])
            except ERRORS as error:
                s.advance(record, 'MANUAL_REQUIRED', digest([type(error).__name__, position]))
                result['journal_state'] = 'MANUAL_REQUIRED'
                raise
            record = s.advance(record, 'ROLLED_BACK', digest(list(observed)))
            result.update(journal_state='ROLLED_BACK', journal_head=record['head'])
        return self.phase('rollback', body)

    # -- housekeeping ---------------------------------------------------------

    def abort(self):
        """Close a rotation that has changed nothing."""
        def body(s, result):
            record = self.in_state(s, 'PREPARED')
            # An attempt file without ACTIVATING: killed between the two writes, before any mutation.
            need(set(self.position(s, record)[0].values()) == {'SOURCE'}, 'position_differs')
            s.advance(record, 'ABORTED', digest('operator-abort'))
            result['journal_state'] = 'ABORTED'
        return self.phase('abort', body)

    def manual(self):
        def body(s, result):
            record = self.in_state(s, 'ACTIVATING', 'VERIFYING', 'ROLLBACK_REQUIRED', 'ROLLING_BACK')
            s.advance(record, 'MANUAL_REQUIRED', digest('operator'))
            result['journal_state'] = 'MANUAL_REQUIRED'
        return self.phase('manual', body)

    def archive(self):
        """Move a closed rotation aside, intact, and retire the registry sealed with the replaced key."""
        def body(s, result):
            record = self.in_state(s, 'COMMITTED', 'ROLLED_BACK', 'ABORTED', 'MANUAL_REQUIRED')
            state, name = state_of(record), s.prepared_name(record)
            manifest, config = s.release(self.p.registry)
            side = {record['source_config_sha256']: 'SOURCE', record['target_config_sha256']: 'TARGET'}.get(sha(config))
            need(side is not None and (state == 'MANUAL_REQUIRED'
                                       or (side == 'TARGET') == (state == 'COMMITTED')), 'registry_ambiguous')
            if state == 'MANUAL_REQUIRED':
                # A human repaired it: prove that one side is entirely in service before closing.
                need(preflight(manifest, config, s.installed(), invoke=self.invoke)['status'] == 'PASS',
                     'runtime_inconsistent')
            if side == 'TARGET':
                with directory(self.p.retired, self.owner) as retired:
                    # Already there after an interrupted archive; never replaced.
                    if exists(s.root, name) or not exists(retired, name):
                        rename_new(name, name, source_fd=s.root, target_fd=retired)
                        os.fsync(retired)
                        os.fsync(s.root)
            folder = self.p.archive / record['transaction_id']
            for path in (folder, folder / 'key-rotation'):
                # Present and empty after an interrupted archive; the exchange below is the only transfer.
                with contextlib.suppress(FileExistsError):
                    os.mkdir(path, 0o700)
            with directory(folder, self.owner) as destination, directory(self.p.archive, self.owner) as archive, \
                    directory(self.p.journal.parent, self.owner) as parent:
                need(os.listdir(destination) == ['key-rotation'] and not os.listdir(folder / 'key-rotation'),
                     'archive_not_empty')
                os.fsync(archive)
                # Atomic: an empty journal directory takes the place of the closed one, which is never missing.
                exchange(self.p.journal.name, 'key-rotation', first_fd=parent, second_fd=destination)
            result.update(archived_state=state, transaction_id=record['transaction_id'], key_in_service=side)
        return self.phase('archive', body)

    def status(self):
        def body(s, result):
            result.update(transaction=None, position=None)
            if NAME not in os.listdir(s.journal):
                return
            record = s.read()
            result.update(transaction=record['transaction_id'], journal_state=state_of(record),
                          journal_head=record['head'], key_generation=record['key_generation'],
                          activation_attempted=ATTEMPT in os.listdir(s.journal))
            with contextlib.suppress(*ERRORS):
                result['position'] = self.position(s, record)[0]
        return self.phase('status', body)


def opens(archive, config):
    try:
        Fernet(generations.backup_key(config)).decrypt(archive)
        return True
    except InvalidToken:
        return False
