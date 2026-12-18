"""Rotation state machine on real files and real signatures, with a simulated container.

The container engine, real interruptions of Docker and the real application are exercised by
scripts/rec_transaction_lab.py; here every file-level interruption point and refusal is.
"""
import base64
import contextlib
import hashlib
import io
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import rec_authority_offline as offline
import rec_authority_provision as provision
import rec_key_generation as generations
import rec_key_rotation as rotation
import rec_key_rotation_cli as cli
import test_rec_key_generation as fixtures
from prod_authorization import canonical as sign_bytes
from rec_business_evidence import CHECKS
from rec_key_rotation_approval import ACTIVATE, PATTERNS, ROLLBACK, verify
from rec_operational_approval import PURPOSE as IMAGE_ACTIVATION
from rec_operational_orchestrator import Authorities
from rec_registry_reader import Registry, sha

ME = os.getuid()
NOW = '%Y-%m-%dT%H:%M:%SZ'
PASS = dict(status='PASS')


class Killed(BaseException):
    """Stands for SIGKILL: no handler of the code under test may catch it."""


class Keys:
    def __init__(self):
        self.k = {r: Ed25519PrivateKey.generate() for r in ('rehearsal', 'operational', 'business')}

    def public(self, role):
        return self.k[role].public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)

    def pin(self, role):
        return hashlib.sha256(self.public(role)).hexdigest()

    def authorities(self, head):
        return Authorities(revocation_head=head, **{r + '_public': self.public(r) for r in self.k},
                           **{r + '_pin': self.pin(r) for r in self.k})

    def sign(self, role, payload, *, age=1, validity=300):
        issued = datetime.now(timezone.utc) - timedelta(seconds=age)
        p = dict(payload, issued_at=issued.strftime(NOW), expires_at=(issued + timedelta(seconds=validity)).strftime(NOW))
        return dict(payload=p, signature=base64.b64encode(self.k[role].sign(sign_bytes(p))).decode())

    def bound(self, purpose, bindings, role='operational', **options):
        return self.sign(role, dict(bindings, schema=1, purpose=purpose, environment='REC'), **options)

    def business(self, done, **changes):
        report = dict({k: done[k] for k in ('transaction_id', 'release_id', 'journal_head', 'generation_sha256')},
                      environment='REC', checks=dict(dict.fromkeys(CHECKS, True), **changes),
                      production_authorized=False)
        return self.sign('business', dict(purpose='DSIG-REC-BUSINESS-EVIDENCE-V1', report=report))


class Engine:
    """One container built from the installed Compose file, as `compose up --force-recreate` does."""

    def __init__(self, host):
        self.host, self.number, self.containers = host, 0, []
        self.rows, self.neighbour, self.outcome, self.healthy = 5, 'started', 'COMPLETED', True
        self.volume = 'a' * 64
        self.up()

    def up(self):
        config = json.loads(self.host.installed.read_bytes())['services']['dsig']
        self.number += 1
        self.containers = [dict(
            Id=('%064x' % self.number), Name='/dsig-rec-dsig-1', Image=self.host.f.old,
            Config=dict(Env=['%s=%s' % kv for kv in config['environment'].items()], Labels={
                'org.opencontainers.image.revision': self.host.f.a, 'com.docker.compose.project': 'dsig-rec',
                'com.docker.compose.service': 'dsig'}),
            State=dict(StartedAt='t%d' % self.number, Status='running',
                       Health=dict(Status='healthy' if self.healthy else 'unhealthy')))]

    def run(self, args):
        assert args == list(rotation.COMMAND)
        if self.outcome != 'NOT_STARTED':
            self.up()
        return dict(outcome=self.outcome)

    def invoke(self, args):
        if args[1:3] == ['container', 'ls']:
            return '\n'.join(c['Id'] for c in self.containers).encode()
        if args[1:3] == ['container', 'inspect']:
            found = [c for c in self.containers if args[3] in (c['Id'], c['Name'][1:])]
            if len(found) != 1:
                raise ValueError('no such container')
            return json.dumps(found).encode()
        if args[1:3] == ['volume', 'inspect']:
            return json.dumps([dict(Name=args[3])]).encode()
        raise AssertionError(args)

    def environment(self):
        container, = self.containers
        return dict(v.split('=', 1) for v in container['Config']['Env'])

    def preflight(self, manifest, config, installed, *, invoke):
        expected = json.loads(config)['services']['dsig']['environment']
        good = installed == config and all(self.environment().get(k) == v for k, v in expected.items())
        return dict(status='PASS' if good else 'FAIL')

    def live(self, cid, *, invoke):
        return dict(integrity=True, foreign_keys=True, tables=dict(requests=dict(rows=self.rows, columns=['id'])))

    def services(self, cid, *, invoke):
        return dict(schema_version=1, rec_id=cid, protected={'f' * 64: self.neighbour})

    def resources(self, cid, *, invoke):
        return dict(schema_version=1, rec_id=cid, volumes={'dsig-rec_dsig-data': self.volume}, networks={'n': 'b' * 64})

    def capture(self, manifest, *, invoke):
        container, = self.containers
        raw = Fernet(self.environment()['DSIG_BACKUP_KEY']).encrypt(b'synthetic database')
        return raw, dict(status='PASS', restore_verified=True, archive_sha256=sha(raw),
                         container_id=container['Id'], started_at=container['State']['StartedAt'])


class Host(fixtures.Host):
    def setUp(self):
        super().setUp()
        for name in ('archive', 'backups', 'revocations'):
            (self.root / name).mkdir(mode=0o700)
        self.paths = rotation.Paths(**{f: getattr(self.paths, f) for f in (
            'registry', 'lock', 'compose', 'generations', 'retired', 'transactions')},
            journal=self.root / 'rehearsal', archive=self.root / 'archive', backups=self.root / 'backups',
            revocations=self.root / 'revocations')
        self.keys, self.engine = Keys(), Engine(self)
        head = provision.init_revocations(self.paths.revocations, owner=ME)['revocation_head']
        self.authorities = self.keys.authorities(head)
        for name, value in dict(preflight=self.engine.preflight, live=self.engine.live, capture=self.engine.capture,
                                services=self.engine.services, resources=self.engine.resources,
                                local_image=lambda *_, **__: PASS).items():
            patcher = patch.object(rotation, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.time = 0
        self.r = self.rotation()
        self.generation = self.prepare()
        self.original = self.tree('releases', 'compose')

    def rotation(self, **options):
        def request(path):
            return dict(status={'/api/health': 'ok', '/api/ready': 'ready'}[path])

        def sleep(seconds):
            self.time += seconds
        return rotation.Rotation(self.authorities, **dict(dict(
            paths=self.paths, owner=ME, invoke=self.engine.invoke, run=self.engine.run, request=request,
            clock=lambda: self.time, sleep=sleep), **options))

    def ok(self, result):
        self.assertEqual(result['status'], 'PASS', result)
        return self.clean(result)

    def blocked(self, result, reason):
        self.assertEqual((result['status'], result['reason']), ('BLOCKED', reason), result)
        return self.clean(result)

    def clean(self, result):
        self.assertIs(result['production_authorized'], False)
        for secret in (self.old, self.new, self.document):
            self.assertNotIn(secret, json.dumps(result))
        return result

    def begin(self):
        return self.ok(self.r.prepare(1, self.generation['anchor_sha256'], self.generation['revision_id']))

    def envelope(self, **options):
        return self.keys.bound(ACTIVATE, self.ok(self.r.bindings())['bindings'], **options)

    def activated(self):
        self.begin()
        return self.ok(self.r.activate(self.envelope()))

    def rollback_envelope(self, **options):
        return self.keys.bound(ROLLBACK, self.ok(self.r.rollback_bindings())['bindings'], **options)

    def key(self, path):
        with Registry(path, owner=ME) as store:
            return {generations.backup_key(store.release(e['release_id'])[1]) for e in store.inventory()}

    def in_service(self):
        return (self.key(self.paths.registry), json.loads(self.installed.read_bytes())['services']['dsig'][
            'environment']['DSIG_BACKUP_KEY'], self.engine.environment()['DSIG_BACKUP_KEY'])

    def assert_key(self, key):
        self.assertEqual(self.in_service(), ({key}, key, key))

    def state(self):
        return self.ok(self.r.status()).get('journal_state')


class NominalTests(Host):
    def test_rotation_commit_and_archive(self):
        begun = self.begin()
        self.assertEqual(self.tree('releases', 'compose'), self.original)
        done = self.ok(self.r.activate(self.envelope()))
        self.assert_key(self.new)
        closed = self.ok(self.r.commit(self.keys.business(done)))
        folder = self.paths.backups / begun['transaction_id']
        with self.assertRaises(Exception):
            Fernet(self.old).decrypt((folder / closed['archive']).read_bytes())
        self.assertTrue(Fernet(self.new).decrypt((folder / closed['archive']).read_bytes()))
        self.assertTrue(Fernet(self.old).decrypt((folder / 'archive.dsigbak').read_bytes()))
        archived = self.ok(self.r.archive())
        self.assertEqual((archived['archived_state'], archived['key_in_service']), ('COMMITTED', 'TARGET'))
        self.assertEqual(os.listdir(self.paths.journal), [])
        self.assertEqual(os.listdir(self.paths.generations), [])
        # The replaced registry is kept byte for byte, and its key can never be prepared again.
        retired = self.paths.retired / 'gen-000001' / 'releases'
        self.assertEqual({str(p.relative_to(retired)): p.read_bytes() for p in retired.rglob('*') if p.is_file()},
                         {k[len('releases/'):]: v[1] for k, v in self.original.items()
                          if k.startswith('releases/') and v[1] is not None})
        self.assertEqual(generations.prepare(self.old, paths=self.paths, owner=ME)['reason'], 'key_already_retired')
        self.assertEqual(generations.prepare(Fernet.generate_key().decode(), paths=self.paths, owner=ME)['generation'], 2)

    def test_rollback_and_second_attempt(self):
        self.activated()
        self.ok(self.r.request_rollback('business_validation_failed'))
        done = self.ok(self.r.rollback(self.rollback_envelope()))
        self.assertEqual(done['journal_state'], 'ROLLED_BACK')
        self.assert_key(self.old)
        self.assertEqual(self.tree('releases', 'compose'), self.original)
        self.assertEqual(self.ok(self.r.archive())['key_in_service'], 'SOURCE')
        self.ok(self.r.commit(self.keys.business(self.activated())))
        self.assert_key(self.new)

    def test_commit_after_another_application_was_redeployed(self):
        # Shared host: a neighbour redeployed between activate and commit is not caused by this transaction.
        done = self.activated()
        self.engine.neighbour = 'redeployed'
        self.ok(self.r.commit(self.keys.business(done)))
        self.assert_key(self.new)

    def test_commit_still_guards_the_rec_volume(self):
        done = self.activated()
        self.engine.volume = 'c' * 64
        self.blocked(self.r.commit(self.keys.business(done)), 'protected_inventory_changed')
        self.engine.volume = 'a' * 64
        self.ok(self.r.commit(self.keys.business(done)))

    def test_abort(self):
        self.begin()
        self.ok(self.r.abort())
        self.ok(self.r.archive())
        self.assertEqual(self.tree('releases', 'compose'), self.original)
        self.begin()


class AuthorizationTests(Host):
    def refused(self, envelope, reason='not_authorized'):
        before = self.tree('releases', 'compose', 'generations', 'rehearsal')
        result = self.blocked(self.r.activate(envelope), reason)
        self.assertFalse(result['container_mutation_attempted'])
        self.assertEqual(self.tree('releases', 'compose', 'generations', 'rehearsal'), before)

    def test_refused_signatures(self):
        self.begin()
        bindings = self.ok(self.r.bindings())['bindings']
        self.refused(self.keys.bound(ACTIVATE, bindings, role='business'))
        self.refused(self.keys.bound(ACTIVATE, bindings, age=400))
        self.refused(self.keys.bound(ACTIVATE, bindings, validity=601))
        self.refused(self.keys.bound(ROLLBACK, bindings))
        self.refused(self.keys.bound(IMAGE_ACTIVATION, bindings))
        for name in set(bindings) - {'nonce'}:
            with self.subTest(binding=name):
                wrong = bindings[name][:-1] + ('0' if bindings[name][-1] != '0' else '1')
                self.refused(self.keys.bound(ACTIVATE, dict(bindings, **{name: wrong})))
        tampered = self.keys.bound(ACTIVATE, bindings)
        tampered['payload']['nonce'] = '0' * 64
        self.refused(tampered)

    def test_revoked_authority(self):
        self.begin()
        envelope = self.envelope()
        head = provision.revoke(self.paths.revocations, 'operational', self.authorities.operational_pin, 'compromise',
                                owner=ME)['revocation_head']
        self.refused(envelope, 'authority_revoked')
        self.authorities = self.keys.authorities(head)
        self.r = self.rotation()
        self.refused(envelope, 'authority_revoked')

    def test_no_replay(self):
        self.begin()
        envelope = self.envelope()
        done = self.ok(self.r.activate(envelope))
        self.blocked(self.r.activate(envelope), 'unexpected_state')
        self.ok(self.r.request_rollback('business_validation_failed'))
        back = self.rollback_envelope()
        self.ok(self.r.rollback(back))
        self.blocked(self.r.rollback(back), 'unexpected_state')
        self.blocked(self.r.commit(self.keys.business(done)), 'unexpected_state')
        self.ok(self.r.archive())
        self.begin()
        self.refused(envelope)

    def test_changes_since_the_signature(self):
        self.begin()
        envelope = self.envelope()
        self.engine.up()
        self.refused(envelope)
        envelope = self.envelope()
        archive, = self.paths.backups.glob('*/archive.dsigbak')
        os.utime(archive, (0, 0))
        self.refused(envelope, 'backup_not_fresh')

    def test_altered_backup(self):
        self.begin()
        archive, = self.paths.backups.glob('*/archive.dsigbak')
        self.write(archive, b'other')
        self.refused(self.envelope(), 'backup_rejected')

    def test_business_evidence(self):
        done = self.activated()
        self.blocked(self.r.commit(self.keys.business(done, rbac_negative=False)), 'business_evidence_rejected')
        self.blocked(self.r.commit(self.keys.business(dict(done, journal_head='0' * 64))), 'business_evidence_rejected')
        self.assertEqual(self.state(), 'VERIFYING')

    def test_offline_tool_signs_what_the_verifier_accepts(self):
        self.begin()
        bindings = self.ok(self.r.bindings())['bindings']
        keys = {r: self.keys.public(r) for r in self.keys.k}
        for kind, purpose in (('key_rotation', ACTIVATE), ('key_rotation_rollback', ROLLBACK)):
            body = offline.validate(kind, {k: bindings[k] for k in PATTERNS[purpose]})
            payload = offline.payload_of(kind, body, 5, datetime.now(timezone.utc))
            signature = base64.b64encode(self.keys.k['operational'].sign(sign_bytes(payload))).decode()
            envelope = dict(payload=payload, signature=signature)
            self.assertTrue(offline.check(kind, envelope, keys))
            self.assertFalse(offline.check(kind, dict(envelope, signature=base64.b64encode(bytes(64)).decode()), keys))
            if purpose == ACTIVATE:
                self.ok(self.r.activate(envelope))

    def test_verifier_needs_three_distinct_authorities(self):
        self.begin()
        bindings = self.ok(self.r.bindings())['bindings']
        envelope = self.keys.bound(ACTIVATE, bindings)
        expected = {k: v for k, v in bindings.items() if k != 'nonce'}
        pin, others = self.keys.pin('operational'), (self.keys.pin('rehearsal'), self.keys.pin('business'))

        def result(**changes):
            return verify(envelope, self.keys.public('operational'), **dict(dict(
                purpose=ACTIVATE, approved_pin=pin, other_pins=others, expected=expected), **changes))['status']
        self.assertEqual(result(), 'PASS')
        for changes in (dict(other_pins=(pin, others[0])), dict(other_pins=others[:1]), dict(approved_pin=others[0]),
                        dict(purpose='other'), dict(expected={})):
            self.assertEqual(result(**changes), 'BLOCKED')


class InterlockTests(Host):
    def test_open_rotation_blocks_everything_else(self):
        self.begin()
        self.blocked(self.r.prepare(1, self.generation['anchor_sha256'], self.generation['revision_id']),
                     'transaction_not_archived')
        self.assertEqual(generations.prepare(Fernet.generate_key().decode(), paths=self.paths, owner=ME)['reason'],
                         'transaction_not_archived')
        # rec_operational_orchestrator.prepare refuses on any entry in this very directory.
        self.assertEqual(self.paths.journal, self.root / 'rehearsal')
        self.assertIn(rotation.NAME, os.listdir(self.paths.journal))

    def test_open_image_transaction_blocks_a_rotation(self):
        self.write(self.root / 'operational' / 'contract.json', b'{}')
        self.blocked(self.r.prepare(1, self.generation['anchor_sha256'], self.generation['revision_id']),
                     'transaction_not_archived')

    def test_lock_busy(self):
        with rotation.exclusive_lock(self.paths.lock, ME):
            self.blocked(self.r.status(), 'deployment_lock_busy')

    def test_tampered_journal(self):
        self.begin()
        path = self.paths.journal / rotation.NAME
        record = json.loads(path.read_bytes())
        for changes in (dict(key_generation=2), dict(backup_sha256='0' * 64), dict(production_authorized=True)):
            self.write(path, json.dumps(dict(record, **changes)).encode())
            self.assertEqual(self.r.bindings()['status'], 'BLOCKED')


class FailureTests(Host):
    def back(self):
        self.ok(self.r.rollback(self.rollback_envelope()))
        self.assert_key(self.old)
        self.assertEqual(self.tree('releases', 'compose'), self.original)
        self.ok(self.r.archive())

    def test_replacement_outcomes(self):
        for outcome, reason in (('TIMEOUT', 'replacement_timeout'), ('FAILED', 'runtime_failed'),
                                ('NOT_STARTED', 'runtime_failed')):
            with self.subTest(outcome=outcome):
                self.begin()
                self.engine.outcome = outcome
                self.blocked(self.r.activate(self.envelope()), reason)
                self.engine.outcome = 'COMPLETED'
                self.assertEqual(self.state(), 'ROLLBACK_REQUIRED')
                self.back()

    def test_unhealthy_container(self):
        self.begin()
        self.engine.healthy = False
        self.blocked(self.r.activate(self.envelope()), 'readiness_failed')
        self.engine.healthy = True
        self.back()

    def test_lost_rows_and_changed_neighbour(self):
        for name, value, reason in (('rows', 4, 'data_integrity'), ('neighbour', 'restarted',
                                                                    'protected_inventory_changed')):
            with self.subTest(name=name):
                self.begin()
                real, before = self.engine.run, getattr(self.engine, name)

                def run(args):
                    setattr(self.engine, name, value)
                    return real(args)
                self.r = self.rotation(run=run)
                self.blocked(self.r.activate(self.envelope()), reason)
                setattr(self.engine, name, before)
                self.r = self.rotation()
                self.back()

    def test_rollback_that_loses_rows_stops_for_a_human(self):
        self.activated()
        self.ok(self.r.request_rollback('business_validation_failed'))
        envelope = self.rollback_envelope()
        self.engine.rows = 4
        result = self.blocked(self.r.rollback(envelope), 'data_integrity')
        self.assertEqual(result['journal_state'], 'MANUAL_REQUIRED')

    def test_two_containers_are_never_guessed(self):
        self.activated()
        self.engine.containers.append(dict(self.engine.containers[0], Id='e' * 64))
        self.blocked(self.r.request_rollback('runtime_failed'), 'manual_required')
        self.assertEqual(self.state(), 'MANUAL_REQUIRED')

    def test_manual_closure_needs_a_consistent_side(self):
        self.activated()
        self.ok(self.r.manual())
        installed = self.installed.read_bytes()
        self.write(self.installed, b'{}')
        self.blocked(self.r.archive(), 'runtime_inconsistent')
        self.write(self.installed, installed)
        self.assertEqual(self.ok(self.r.archive())['key_in_service'], 'TARGET')

    def test_new_archive_must_use_the_new_key(self):
        done = self.activated()

        def stale(manifest, *, invoke):
            raw, proof = self.engine.capture(manifest, invoke=invoke)
            raw = Fernet(self.old).encrypt(b'x')
            return raw, dict(proof, archive_sha256=sha(raw))
        with patch.object(rotation, 'capture', stale):
            self.blocked(self.r.commit(self.keys.business(done)), 'archive_under_unexpected_key')
        self.assertEqual(self.state(), 'VERIFYING')


class InterruptionTests(Host):
    def killed(self, name, call, *, after):
        """Die just before, or just after, the first call to one of the mutating steps."""
        real = getattr(rotation, name) if hasattr(rotation, name) else getattr(self.r, name)

        def die(*args, **kwargs):
            if after:
                real(*args, **kwargs)
            raise Killed
        owner = rotation if hasattr(rotation, name) else self.r
        with patch.object(owner, name, die), self.assertRaises(Killed):
            call()

    def test_activation_killed_at_each_mutation(self):
        expected = {('replace', False): ('SOURCE', 'SOURCE', 'SOURCE'), ('replace', True): ('SOURCE', 'TARGET', 'SOURCE'),
                    ('exchange', False): ('SOURCE', 'TARGET', 'SOURCE'), ('exchange', True): ('TARGET', 'TARGET', 'SOURCE'),
                    ('run', False): ('TARGET', 'TARGET', 'SOURCE'), ('run', True): ('TARGET', 'TARGET', 'TARGET')}
        for (name, after), sides in expected.items():
            with self.subTest(name=name, after=after):
                self.r = self.rotation()
                self.begin()
                envelope = self.envelope()
                self.killed(name, lambda: self.r.activate(envelope), after=after)
                self.r = self.rotation()
                status = self.ok(self.r.status())
                self.assertEqual(status['journal_state'], 'ACTIVATING')
                self.assertEqual(status['position'], dict(zip(('registry', 'configuration', 'runtime'), sides)))
                self.blocked(self.r.activate(envelope), 'unexpected_state')
                self.ok(self.r.request_rollback('runtime_failed'))
                self.ok(self.r.rollback(self.rollback_envelope()))
                self.assert_key(self.old)
                self.assertEqual(self.tree('releases', 'compose'), self.original)
                self.ok(self.r.archive())

    def test_rollback_killed_at_each_mutation_is_left_to_a_human(self):
        for name, after in (('replace', True), ('exchange', True), ('run', False)):
            with self.subTest(name=name):
                self.r = self.rotation()
                self.activated()
                self.ok(self.r.request_rollback('runtime_failed'))
                envelope = self.rollback_envelope()
                self.killed(name, lambda: self.r.rollback(envelope), after=after)
                self.r = self.rotation()
                self.assertEqual(self.state(), 'ROLLING_BACK')
                self.blocked(self.r.rollback(envelope), 'unexpected_state')
                self.ok(self.r.manual())
                self.blocked(self.r.archive(), 'runtime_inconsistent')
                # The documented repair: one side entirely back in service.
                if self.key(self.paths.registry) == {self.new}:
                    os.rename(self.paths.registry, self.root / 'swap')
                    os.rename(self.paths.generations / 'gen-000001' / 'releases', self.paths.registry)
                    os.rename(self.root / 'swap', self.paths.generations / 'gen-000001' / 'releases')
                self.engine.up()
                self.assertEqual(self.ok(self.r.archive())['key_in_service'], 'SOURCE')

    def test_killed_between_the_attempt_and_the_journal(self):
        self.begin()
        envelope = self.envelope()
        with patch.object(rotation.Session, 'advance', side_effect=Killed), self.assertRaises(Killed):
            self.r.activate(envelope)
        self.blocked(self.r.activate(envelope), 'activation_already_attempted')
        self.ok(self.r.abort())
        self.ok(self.r.archive())
        self.assertEqual(self.tree('releases', 'compose'), self.original)

    def test_archive_killed_around_the_journal_transfer(self):
        for after in (False, True):
            with self.subTest(after=after):
                self.r = self.rotation()
                begun = self.begin()
                self.ok(self.r.abort())
                self.killed('exchange', self.r.archive, after=after)
                if not after:
                    self.assertEqual(self.state(), 'ABORTED')
                    self.ok(self.r.archive())
                self.assertEqual(os.listdir(self.paths.journal), [])
                kept = self.paths.archive / begun['transaction_id'] / 'key-rotation' / rotation.NAME
                self.assertEqual(rotation.state_of(json.loads(kept.read_bytes())), 'ABORTED')

    def test_archive_killed_after_retiring_the_registry(self):
        self.ok(self.r.commit(self.keys.business(self.activated())))
        real = rotation.rename_new

        def die(*args, **kwargs):
            real(*args, **kwargs)
            raise Killed
        with patch.object(rotation, 'rename_new', die), self.assertRaises(Killed):
            self.r.archive()
        self.ok(self.r.archive())
        self.assertEqual(os.listdir(self.paths.retired), ['gen-000001'])


class CommandTests(unittest.TestCase):
    PINS = ['--rehearsal-pin', 'a', '--operational-pin', 'b', '--business-pin', 'c', '--revocation-head', 'd',
            '--authorities', '/nowhere']

    def run_main(self, *args, uid=0):
        calls, out = [], io.StringIO()

        class Fake:
            def __init__(self, authorities):
                pass

            def __getattr__(self, name):
                # A phase the engine does not have must fail here as it would for an operator.
                getattr(rotation.Rotation, name)
                return lambda *a: calls.append((name, a)) or dict(status='PASS')
        with patch.object(cli, 'Rotation', Fake), patch.object(cli, 'authorities', lambda *_: None), \
                patch.object(cli, 'envelope', lambda path: 'read:' + path), \
                patch.object(cli.os, 'geteuid', lambda: uid), contextlib.redirect_stdout(out):
            code = cli.main([*self.PINS, *args])
        return code, calls, json.loads(out.getvalue())

    def test_each_phase_reaches_the_engine_once(self):
        for args, call in ((('prepare', '1', '--anchor', 'x', '--revision', 'y'), ('prepare', (1, 'x', 'y'))),
                           (('request-rollback', 'runtime_failed'), ('request_rollback', ('runtime_failed',))),
                           *(((n, 'e.json'), (n, ('read:e.json',))) for n in ('activate', 'commit', 'rollback')),
                           *(((n,), (n.replace('-', '_'), ())) for n in (
                               'status', 'bindings', 'rollback-bindings', 'abort', 'manual', 'archive'))):
            with self.subTest(phase=args[0]):
                self.assertEqual(self.run_main(*args)[:2], (0, [call]))

    def test_root_only(self):
        code, calls, report = self.run_main('status', uid=1000)
        self.assertEqual((code, calls, report['status'], report['reason']), (1, [], 'BLOCKED', 'setup_ValueError'))


if __name__ == '__main__':
    unittest.main()
