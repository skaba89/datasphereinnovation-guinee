"""Real files, registry, locks, git and cryptography; Docker and GitHub are simulated here."""
import gzip
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

import rec_candidate_admission as admission
import rec_registry_cli
import test_rec_ci_readonly_client as ci_fixture
import test_rec_docker_tar_policy as tar_fixture
import test_rec_registry_reader as fixtures
from rec_registry_reader import Registry, decode, sha
from rec_transaction_journal import canonical

ROOT = Path(__file__).resolve().parent
ACTIVE_IMAGE = 'sha256:' + 'c' * 64


class FakeDocker:
    def __init__(self, revision, image, driver='config'):
        self.images, self.tags, self.calls, self.loads = {}, {}, [], []
        self.revision, self.image, self.driver = revision, image, driver
        self.extra = None
        self.change = lambda obj: None

    def add(self, image, revision):
        self.images[image] = dict(Id=image, Os='linux', Architecture='amd64', Config=dict(
            User='10001:10001', Volumes=None, Labels={'org.opencontainers.image.revision': revision}))

    def load(self, stream):
        self.loads.append(os.pread(stream.fileno(), os.fstat(stream.fileno()).st_size, 0))
        self.add(self.image, self.revision)
        self.change(self.images[self.image])
        if self.extra:
            self.add(self.extra, self.revision)

    def __call__(self, args):
        self.calls.append(args[1:])
        if args[1] == 'info':
            rows = [['driver-type', 'io.containerd.snapshotter.v1']] if self.driver == 'descriptor' else [['x', 'y']]
            return json.dumps(rows).encode()
        if args[1:3] == ['image', 'inspect']:
            found = self.images.get(self.tags.get(args[3], args[3]))
            if found is None:
                raise subprocess.CalledProcessError(1, args)
            return json.dumps([found]).encode()
        if args[1:3] == ['image', 'ls']:
            return '\n'.join(self.tags if '--format' in args else self.images).encode()
        if args[1:3] == ['image', 'tag']:
            self.tags[args[4]] = args[3]
            return b''
        raise AssertionError(args)


class Case(unittest.TestCase):
    identity_mode = 'config'

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.owner = os.getuid()
        self.git_checkout()
        self.registry_fixture()
        self.artifact_fixture()
        self.docker = FakeDocker(self.revision, self.image, 'config' if self.identity_mode == 'config' else 'descriptor')
        self.docker.add(ACTIVE_IMAGE, self.f.a)
        self.docker.tags['dsig-rec-suite:' + self.f.a] = ACTIVE_IMAGE
        self.key = Fernet.generate_key().decode()
        self.backup = self.root / 'backup.dsigbak'
        self.write(self.backup, Fernet(self.key.encode()).encrypt(b'database'))
        self.before = self.protected()

    def write(self, path, raw):
        path.write_bytes(raw)
        path.chmod(0o600)

    def git_checkout(self):
        self.checkout = self.root / 'checkout'
        self.checkout.mkdir()
        (self.checkout / 'server.py').write_text('x')
        for args in (['init', '-q'], ['add', '.'],
                     ['-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qm', 'x']):
            subprocess.run(['git', '-C', str(self.checkout), *args], check=True, capture_output=True)
        self.revision = subprocess.run(['git', '-C', str(self.checkout), 'rev-parse', 'HEAD'], check=True,
                                       capture_output=True, text=True).stdout.strip()

    def registry_fixture(self):
        self.f = fixtures.fixtures.PromotionPlanTests()
        self.f.setUp()
        directories = {n: self.root / n for n in ('registry', 'evidence', 'staging', 'run')}
        for path in directories.values():
            path.mkdir(mode=0o700)
        self.write(directories['run'] / 'global.lock', b'')
        self.registry = directories['registry']
        self.write(self.registry / 'active.json', canonical(dict(
            schema_version=1, active_release=self.f.a, previous_release=None, environment='REC',
            production_authorized=False)))
        entry = self.registry / self.f.a
        entry.mkdir(mode=0o700)
        manifest = canonical(self.f.active)
        self.write(entry / 'manifest.json', manifest)
        self.write(entry / 'compose.approved.json', self.f.before)
        self.write(entry / 'SHA256SUMS', (sha(self.f.before) + '  compose.approved.json\n' + sha(manifest)
                                         + '  manifest.json\n').encode())
        self.paths = admission.Paths(self.registry, directories['run'] / 'global.lock', directories['evidence'],
                                     directories['staging'])
        self.evidence = directories['evidence'] / self.revision

    def artifact_fixture(self):
        t = tar_fixture.DockerTarPolicyTests()
        t.setUp()
        t.commit, t.identity_mode = self.revision, self.identity_mode
        tar = t.archive()
        self.image = t.image
        archive = gzip.compress(tar)
        self.ci = dict(status='PASS', scope='ci_evidence_chain_review', metadata_authenticated=True,
                       artifact_bytes_verified=True, checks=dict(metadata=True, archive=True, stable_evidence=True),
                       run_id=123, run_attempt=1, git_commit=self.revision, ci_image_id=self.image,
                       report_sha256='c' * 64)
        self.manifest = dict(schema_version=1, scope='ci_qualified_image_candidate', git_commit=self.revision,
                             image_id=self.image, run_id='123', run_attempt='1', architecture='linux/amd64',
                             archive_file='image.tar.gz', archive_size=len(archive),
                             archive_sha256=hashlib.sha256(archive).hexdigest(), report_sha256='c' * 64,
                             uncompressed_size=len(tar), workflow_success_verified=False, operational_permit=False,
                             production_authorized=False, activation_executed=False)
        self.artifact = self.root / 'artifact'
        self.artifact.mkdir(mode=0o700)
        self.archive = archive
        self.write(self.artifact / 'image.tar.gz', archive)
        self.write(self.artifact / 'manifest.json', json.dumps(self.manifest).encode())

    def protected(self):
        return {str(p.relative_to(self.registry)): p.read_bytes() for p in self.registry.rglob('*') if p.is_file()}

    def files(self):
        return sorted(p.name for p in self.evidence.iterdir()) if self.evidence.exists() else []

    # Phases
    def options(self):
        return dict(paths=self.paths, owner=self.owner)

    def load(self, **kw):
        kw.setdefault('loader', self.docker.load)
        return admission.load(self.revision, self.artifact, kw.pop('ci', self.ci), invoke=self.docker,
                              **self.options(), **kw)

    def facts(self, **expected):
        result = dict(status='PASS', checks=dict(metadata_retrieved=True, metadata_policy=True, stable_run=True),
                      metadata_authenticated=True, git_commit=expected['commit'], run_id=expected['run_id'],
                      run_attempt=expected['attempt'],
                      jobs=[dict(id=i, name='job%d' % i, conclusion='success') for i in range(1, 6)])
        self.adjust(result)
        return result

    @staticmethod
    def adjust(_result):
        pass

    def prove(self):
        return admission.prove_ci(self.revision, self.facts, **self.options())

    def report(self, checkout, commit, image):
        return dict(status='PASS', checks=dict(admission.IMAGE_CHECKS), file_count=1, git_commit=commit,
                    image_id=image, revision_required=True, ci_local=False, qualification_local=True,
                    production_authorized=False)

    def verify(self, verifier=None):
        return admission.verify_image(self.revision, self.checkout, verifier or self.report, **self.options())

    def restore(self, image, key, payload):
        self.assertIn(image, (self.image, ACTIVE_IMAGE))
        self.restores.append((image, payload))
        return dict(sqlite_integrity='PASS', foreign_keys='PASS', health='PASS', ready='PASS', rows_preserved=True,
                    sessions_invalidated=True, rows=20, tables=5), b'migrated-by-' + image.encode()

    def business(self, image, key):
        self.assertEqual(image, self.image)
        self.assertNotEqual(key, self.key)
        facts = admission.BUSINESS_KEYS - {'health', 'ready', 'schema', 'sqlite_integrity', 'synthetic_data_only'}
        return dict(facts=dict.fromkeys(facts, True), written=dict.fromkeys('abcdef', 1)), b'written'

    def suite(self, image, ref, revision, checkout, invoke):
        self.assertEqual((image, ref), (self.image, 'dsig-rec-suite:' + self.revision))
        return dict(passed=True, tests=10, exit_code=0, summary='', output_sha256='0' * 64)

    def qualify(self, **runners):
        self.restores = []
        options = dict(suite=self.suite, restore=self.restore, business=self.business, containers=lambda invoke: ['x'],
                       consolidated=lambda *a: dict(status='PASS', cleanup_independently_verified=True))
        options.update(runners)
        return admission.qualify(self.revision, self.checkout, self.backup, self.key, invoke=self.docker,
                                 runners=admission.Runners(**options), **self.options())

    def register(self, **kw):
        return admission.register(self.revision, invoke=self.docker, **self.options(), **kw)

    def passed(self, result):
        self.assertEqual(result['status'], 'PASS', result)
        for flag in admission.FLAGS:
            self.assertIs(result.get(flag, False), False)
        return result

    def blocked(self, result, reason):
        self.assertEqual((result['status'], result['reason']), ('BLOCKED', reason))
        self.assertEqual(self.protected(), self.before)
        self.assertEqual(list(self.paths.staging.iterdir()), [])
        self.assertFalse([n for n in self.files() if n.startswith('.')])

    def until(self, phase):
        for name in ('load', 'prove', 'verify', 'qualify'):
            if name == phase:
                return
            self.passed(getattr(self, name)())


class WholeTests(Case):
    def test_all_phases(self):
        self.until('register')
        result = self.passed(self.register())
        self.assertEqual(result['qualification'], 'QUALIFIED_INACTIVE')
        # The consumer's own entry points accept what was produced.
        for action in ('qualify', 'promote'):
            self.assertEqual(rec_registry_cli.run(action, self.revision, registry=self.registry, lock=self.paths.lock,
                                                  evidence_root=self.paths.evidence, owner=self.owner)['status'], 'PASS')
        after = self.protected()
        self.assertEqual({k: after[k] for k in self.before}, self.before)
        self.assertEqual(set(after) - set(self.before), {self.revision + '/' + n for n in
                         ('manifest.json', 'compose.approved.json', 'SHA256SUMS')})
        old, new = decode(self.f.before), decode(after[self.revision + '/compose.approved.json'])
        self.assertEqual(new['services']['dsig'].pop('image'), 'dsig-rec-suite:' + self.revision)
        old['services']['dsig'].pop('image')
        self.assertEqual(old, new)
        self.assertEqual({p.stat().st_mode & 0o777 for p in self.evidence.iterdir()}, {0o600})
        self.assertEqual(list(self.paths.staging.iterdir()), [])
        self.assertNotIn(self.key.encode(), b''.join(p.read_bytes() for p in self.evidence.iterdir()))
        # Only images were touched: no container, volume or network command exists.
        self.assertEqual({c[0] for c in self.docker.calls}, {'info', 'image'})
        self.assertEqual({c[1] for c in self.docker.calls if c[0] == 'image'}, {'inspect', 'ls', 'tag'})

    def test_restore_directions(self):
        self.until('qualify')
        self.passed(self.qualify())
        payload = self.backup.read_bytes()
        self.assertEqual(self.restores, [
            (self.image, payload), (ACTIVE_IMAGE, b'migrated-by-' + self.image.encode()),
            (ACTIVE_IMAGE, payload), (ACTIVE_IMAGE, b'written')])

    def test_no_phase_overwrites(self):
        self.until('register')
        self.passed(self.register())
        before = {p.name: p.read_bytes() for p in self.evidence.iterdir()}
        for phase in (self.prove, self.verify, self.qualify):
            self.assertEqual(phase()['reason'], 'already_exists')
        self.assertEqual({p.name: p.read_bytes() for p in self.evidence.iterdir()}, before)

    def test_phase_order(self):
        for phase in (self.prove, self.verify, self.qualify, self.register):
            self.blocked(phase(), 'previous_phase_missing')
        self.passed(self.load())
        self.blocked(self.qualify(), 'previous_phase_missing')
        self.blocked(self.register(), 'previous_phase_missing')

    def test_invalid_revision(self):
        self.assertEqual(admission.load('../x', self.artifact, self.ci, **self.options())['reason'], 'invalid_revision')

    def test_unsafe_evidence_directory(self):
        self.evidence.mkdir(mode=0o755)
        self.evidence.chmod(0o755)
        self.assertEqual(self.load()['status'], 'BLOCKED')
        self.assertFalse(self.docker.loads)

    def test_lock_busy(self):
        self.until('register')
        with rec_registry_cli.exclusive_lock(self.paths.lock, self.owner):
            self.blocked(self.register(), 'deployment_lock_busy')
            os.unlink(self.evidence / 'qualification-consolidated.json')
            self.blocked(self.qualify(), 'deployment_lock_busy')


class LoadTests(Case):
    def test_exact_bytes_loaded_and_rerun_is_identical(self):
        first = self.passed(self.load())
        self.assertEqual(self.docker.loads, [self.archive])
        self.assertEqual(self.passed(self.load()), first)
        self.assertEqual(len(self.docker.loads), 1)
        self.assertEqual(self.files(), [admission.LOAD])

    def refused(self, reason, **kw):
        self.blocked(self.load(**kw), reason)
        self.assertEqual(self.files(), [])
        self.assertNotIn('dsig-rec-suite:' + self.revision, self.docker.tags)

    def test_tampered_archive(self):
        data = bytearray(self.archive)
        data[len(data) // 2] ^= 1
        self.write(self.artifact / 'image.tar.gz', bytes(data))
        self.refused('artifact_rejected')
        self.assertFalse(self.docker.loads)

    def test_tampered_archive_with_matching_manifest(self):
        tar = bytearray(gzip.decompress(self.archive))
        tar[tar.index(b'layer fixture')] ^= 1
        forged = gzip.compress(bytes(tar))
        self.manifest.update(archive_size=len(forged), archive_sha256=hashlib.sha256(forged).hexdigest())
        self.write(self.artifact / 'image.tar.gz', forged)
        self.write(self.artifact / 'manifest.json', json.dumps(self.manifest).encode())
        self.refused('tar_policy_rejected')
        self.assertFalse(self.docker.loads)

    def test_artifact_swapped_after_verification(self):
        real = admission.preload

        def swap(directory, ci, owner):
            result = real(directory, ci, owner=owner)
            for path in (self.artifact / 'image.tar.gz', Path(directory) / 'image.tar.gz'):
                path.unlink()
                self.write(path, b'attacker')
            return result
        with patch.object(admission, 'preload', swap):
            self.passed(self.load())
        self.assertEqual(self.docker.loads, [self.archive])

    def test_copy_modified_in_place_before_load(self):
        real = admission.inspect_tar

        def modify(stream, **kw):
            result = real(stream, **kw)
            with open('/proc/self/fd/%d' % stream.fileno(), 'r+b') as target:
                target.write(b'attacker')
            return result
        with patch.object(admission, 'inspect_tar', modify):
            self.refused('archive_changed')
        self.assertFalse(self.docker.loads)

    def test_copy_modified_in_place_during_load(self):
        def loader(stream):
            self.docker.load(stream)
            with open('/proc/self/fd/%d' % stream.fileno(), 'r+b') as target:
                target.write(b'attacker')
        self.refused('archive_changed', loader=loader)

    def test_real_loader_streams_from_the_start(self):
        seen = []

        def fake(args, stdin, **kw):
            seen.append(os.read(stdin.fileno(), 1 << 20))
        with open(self.artifact / 'image.tar.gz', 'rb') as stream:
            stream.read(5)
            with patch.object(admission.subprocess, 'run', fake):
                admission.docker_load(stream)
        self.assertEqual(seen, [self.archive])

    def test_other_tag_owner(self):
        other = 'sha256:' + 'e' * 64
        self.docker.add(other, self.revision)
        self.docker.tags['dsig-rec-suite:' + self.revision] = other
        self.blocked(self.load(), 'tag_already_exists')
        self.assertFalse(self.docker.loads)
        self.assertEqual(self.docker.tags['dsig-rec-suite:' + self.revision], other)

    def test_store_semantics(self):
        self.docker.driver = 'descriptor'
        self.refused('image_store_semantics_mismatch')
        self.assertFalse(self.docker.loads)

    def test_additional_image_loaded(self):
        self.docker.extra = 'sha256:' + 'e' * 64
        self.refused('unexpected_images_after_load')

    def test_loaded_image_properties(self):
        for change in (lambda o: o['Config']['Labels'].update({'org.opencontainers.image.revision': 'f' * 40}),
                       lambda o: o['Config']['Labels'].update({'com.dsig.image.role': 'test-only'}),
                       lambda o: o['Config'].update(Volumes={'/app/data': {}}),
                       lambda o: o['Config'].update(User='0'), lambda o: o.update(Architecture='arm64')):
            self.docker.images.pop(self.image, None)
            self.docker.change = change
            self.refused('loaded_image_rejected')

    def test_wrong_commit_or_unauthenticated_ci(self):
        for change in (dict(git_commit='f' * 40), dict(metadata_authenticated=False), dict(status='BLOCKED'),
                       dict(ci_image_id='sha256:' + 'f' * 64), dict(run_id=124), dict(report_sha256='d' * 64)):
            self.refused('artifact_rejected', ci=dict(self.ci, **change))
        self.assertFalse(self.docker.loads)

    def test_unsafe_artifact(self):
        path = self.artifact / 'image.tar.gz'
        path.chmod(0o644)
        self.refused('unsafe_artifact')
        path.chmod(0o600)
        os.link(path, self.root / 'link')
        self.refused('unsafe_artifact')
        os.unlink(self.root / 'link')
        self.write(self.artifact / 'extra', b'x')
        self.refused('unexpected_artifact_files')

    def test_crash_after_load_then_rerun(self):
        with patch.object(admission, 'publish', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.load()
        self.assertEqual((self.files(), list(self.paths.staging.iterdir())), ([], []))
        self.passed(self.load())
        self.assertEqual(len(self.docker.loads), 1)

    def test_existing_different_record(self):
        self.evidence.mkdir(mode=0o700)
        self.write(self.evidence / admission.LOAD, b'{}')
        self.blocked(self.load(), 'already_exists')
        self.assertEqual((self.evidence / admission.LOAD).read_bytes(), b'{}')


class DescriptorStoreTests(Case):
    identity_mode = 'manifest'

    def test_containerd_image_on_containerd_store(self):
        self.passed(self.load())

    def test_containerd_image_on_classic_store(self):
        self.docker.driver = 'config'
        self.blocked(self.load(), 'image_store_semantics_mismatch')
        self.assertFalse(self.docker.loads)


class IndexStoreTests(DescriptorStoreTests):
    identity_mode = 'index'


class EvidenceTests(Case):
    def test_ci_facts(self):
        self.passed(self.load())
        for change in (dict(metadata_authenticated=False), dict(status='BLOCKED'), dict(git_commit='f' * 40),
                       dict(run_id=9), dict(run_attempt=2), dict(jobs=[]), dict(checks=dict(stable_run=False)),
                       dict(jobs=[dict(id=1, name='x', conclusion='success')] * 5),
                       dict(jobs=[dict(id=i, name='x', conclusion='failure' if i == 1 else 'success')
                                  for i in range(5)])):
            self.adjust = lambda r, change=change: r.update(change)
            self.blocked(self.prove(), 'ci_not_proven')
            self.assertEqual(self.files(), [admission.LOAD])

    def test_retrieve_supplies_the_job_facts(self):
        f = ci_fixture.ReadonlyClientTests()
        f.setUp()
        result = f.check()
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(len({j['id'] for j in result['jobs']}), 5)
        self.assertEqual({j['conclusion'] for j in result['jobs']}, {'success'})

    def test_image_report(self):
        self.passed(self.load())
        for change in (dict(status='FAIL'), dict(image_id=ACTIVE_IMAGE), dict(git_commit='f' * 40),
                       dict(ci_local=True), dict(revision_required=False),
                       dict(checks=dict(admission.IMAGE_CHECKS, content_matches='FAIL'))):
            self.blocked(self.verify(lambda *a, c=change: dict(self.report(*a), **c)), 'image_content_rejected')
            self.assertEqual(self.files(), [admission.LOAD])

    def test_checkout(self):
        self.passed(self.load())
        (self.checkout / 'server.py').write_text('changed')
        self.blocked(self.verify(), 'checkout_mismatch')
        subprocess.run(['git', '-C', str(self.checkout), 'commit', '-qam', 'y'], check=True, capture_output=True,
                       env=dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.invalid',
                                GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.invalid'))
        self.blocked(self.verify(), 'checkout_mismatch')
        link = self.root / 'link'
        link.symlink_to(self.checkout)
        self.checkout = link
        self.blocked(self.verify(), 'unsafe_checkout')

    def test_failing_qualification_leaves_no_evidence(self):
        self.until('qualify')
        before = self.files()

        def bad_restore(image, change, nth):
            def run(target, key, payload):
                report, data = self.restore(target, key, payload)
                return (dict(report, **change), data) if len(self.restores) == nth else (report, data)
            return dict(restore=run)

        def bad_business(**change):
            return dict(business=lambda i, k: (dict(self.business(i, k)[0], **change), b'written'))
        cases = [(bad_restore(None, change, nth), 'restore_rejected') for nth in (1, 2, 3)
                 for change in (dict(health='FAIL'), dict(rows_preserved=False), dict(foreign_keys='FAIL'), dict(rows=0))]
        cases += [
            (bad_restore(None, dict(rows=19), 2), 'restore_rejected'),
            (bad_restore(None, dict(ready='FAIL'), 4), 'business_rollback_rejected'),
            (bad_restore(None, dict(rows=5), 4), 'business_rollback_rejected'),
            (bad_business(facts={}), 'business_write_rejected'),
            (bad_business(written=dict.fromkeys('abcdef', 0)), 'business_write_rejected'),
            (dict(consolidated=lambda *a: dict(status='BLOCKED', cleanup_independently_verified=True)),
             'business_write_rejected'),
            (dict(consolidated=lambda *a: dict(status='PASS', cleanup_independently_verified=False)),
             'business_write_rejected'),
            (dict(suite=lambda *a, **k: dict(passed=False, tests=10)), 'unit_suite_failed'),
            (dict(suite=lambda *a, **k: dict(passed=True, tests=0)), 'unit_suite_failed'),
            (dict(restore=lambda *a: (_ for _ in ()).throw(subprocess.CalledProcessError(1, 'x'))),
             'error_CalledProcessError'),
        ]
        for runners, reason in cases:
            with self.subTest(reason=reason):
                self.blocked(self.qualify(**runners), reason)
                self.assertEqual(self.files(), before)

    def test_environment_changes_during_qualification(self):
        self.until('qualify')
        before = self.files()
        seen = iter((['x'], ['x', 'y']))
        self.blocked(self.qualify(containers=lambda invoke: next(seen)), 'container_inventory_changed')

        def moves_tag(*a, **k):
            self.docker.tags['dsig-rec-suite:' + self.revision] = ACTIVE_IMAGE
            return self.suite(*a, **k)
        self.blocked(self.qualify(suite=moves_tag), 'inputs_changed')
        self.docker.tags['dsig-rec-suite:' + self.revision] = self.image

        def replaces_backup(*a, **k):
            self.write(self.backup, b'other')
            return self.suite(*a, **k)
        self.blocked(self.qualify(suite=replaces_backup), 'inputs_changed')
        self.assertEqual(self.files(), before)

    def test_wrong_key_and_unsafe_backup(self):
        self.until('qualify')
        good, self.key = self.key, Fernet.generate_key().decode()
        self.blocked(self.qualify(), 'error_ValueError')
        self.key = good
        self.backup.chmod(0o644)
        self.blocked(self.qualify(), 'error_ValueError')
        self.assertEqual(self.restores, [])

    def test_crash_between_raw_results_and_evidence(self):
        self.until('qualify')
        real = admission.publish

        def crash(fd, name, raw):
            if name == admission.NAMES[0]:
                raise KeyboardInterrupt
            real(fd, name, raw)
        with patch.object(admission, 'publish', crash), self.assertRaises(KeyboardInterrupt):
            self.qualify()
        self.assertNotIn(admission.NAMES[0], self.files())
        self.passed(self.qualify())
        self.passed(self.register())

    def test_crash_during_publication(self):
        self.until('verify')
        with patch.object(admission, 'rename_new', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.verify()
        self.assertFalse([n for n in self.files() if n.startswith('.') or n == 'image-verification.json'])
        self.passed(self.verify())

    def test_rename_never_replaces(self):
        a, b = self.root / 'a', self.root / 'b'
        for path in (a, b):
            path.mkdir(mode=0o700)
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            # A plain rename would silently replace an empty directory.
            with self.assertRaises(FileExistsError):
                admission.rename_new('a', 'b', source_fd=fd, target_fd=fd)
        finally:
            os.close(fd)
        self.assertTrue(a.is_dir())

    def test_business_worker_is_valid_python(self):
        compile(admission.BUSINESS_WORKER, 'worker', 'exec')
        self.assertIn(admission.BUSINESS_WORKER, admission.pra_restore.isolation_args(
            'dsig-pra-' + 'a' * 32, ACTIVE_IMAGE, admission.BUSINESS_WORKER))


class SuiteTests(Case):
    def run_suite(self, output, code=0, moved=False):
        self.passed(self.load())
        self.docker.images[self.image]['RootFS'] = dict(Layers=['l1'])
        ref, built, calls = 'dsig-rec-suite:' + self.revision, 'sha256:' + '9' * 64, []

        def fake(args, **kw):
            calls.append(args)
            if args[:2] == ['/usr/bin/docker', 'build']:
                self.docker.add(built, self.revision)
                self.docker.images[built].update(RootFS=dict(Layers=['l1', 'l2']))
                self.docker.images[built]['Config']['Labels']['com.dsig.image.role'] = 'test-only'
                self.docker.tags[args[args.index('-t') + 1]] = built
                if moved:
                    self.docker.tags[ref] = ACTIVE_IMAGE
            return subprocess.CompletedProcess(args, code if args[1] == 'run' else 0, output)
        with patch.object(admission.subprocess, 'run', fake):
            try:
                return admission.unit_suite(self.image, ref, self.revision, self.checkout, invoke=self.docker)
            finally:
                self.calls = calls

    def test_verdict_comes_from_the_run(self):
        ok = b'...\nRan 12 tests in 1.0s\n\nOK (skipped=1)\n'
        self.assertEqual((self.run_suite(ok)['passed'], self.run_suite(ok)['tests']), (True, 12))
        for output, code in ((ok, 1), (b'Ran 0 tests in 0s\n\nOK\n', 0), (b'', 0),
                             (b'Ran 5 tests in 1s\n\nFAILED (failures=1)\n', 0), (ok + ok, 0)):
            self.assertFalse(self.run_suite(output, code)['passed'])

    def test_isolation_and_cleanup(self):
        self.run_suite(b'Ran 1 test in 1s\n\nOK\n')
        run = next(c for c in self.calls if c[1] == 'run')
        for flag in ('--network=none', '--read-only', '--cap-drop=ALL', '--security-opt=no-new-privileges', '--pull=never'):
            self.assertIn(flag, run)
        for flag in ('-v', '--volume', '--mount', '-p', '--privileged'):
            self.assertNotIn(flag, run)
        tag = next(c for c in self.calls if c[1] == 'build')
        self.assertEqual(self.calls[-1], ['/usr/bin/docker', 'image', 'rm', tag[tag.index('-t') + 1]])

    @unittest.skipUnless(os.path.isfile('/bin/sh'), 'POSIX shell required')
    def test_suite_command_keeps_python_out_of_pid_1_and_its_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / 'python'
            fake.write_text(chr(10).join(('#!/bin/sh', 'echo $PPID', 'exit $CODE', '')))
            fake.chmod(0o700)
            for code in ('0', '1'):
                env = dict(os.environ, PATH=tmp + os.pathsep + os.environ['PATH'], CODE=code)
                child = subprocess.Popen(['/bin/sh', '-ec', admission.SUITE[admission.SUITE.index('{'):]], env=env,
                                         stdout=subprocess.PIPE)
                output = child.communicate(timeout=30)[0]
                self.assertEqual((child.returncode, int(output)), (int(code), child.pid))

    def test_tag_moved_during_build(self):
        with self.assertRaises(admission.Blocked):
            self.run_suite(b'Ran 1 test in 1s\n\nOK\n', moved=True)
        self.assertFalse([c for c in self.calls if c[1] == 'run'])


class RegisterTests(Case):
    def setUp(self):
        super().setUp()
        self.until('register')

    def rewrite(self, name, **change):
        path = self.evidence / name
        self.write(path, canonical(dict(decode(path.read_bytes()), **change)))

    def test_changed_evidence(self):
        for name, change, reason in (
                ('qualification-consolidated.json', dict(image_id=ACTIVE_IMAGE), 'evidence_mismatch'),
                ('qualification-consolidated.json', dict(raw_results_sha256='0' * 64), 'previous_phase_missing'),
                ('qualification-consolidated.json', dict(baseline_image_id='sha256:' + 'f' * 64), 'plan_rejected'),
                ('qualification-consolidated.json', dict(qualification_status='x'), 'plan_rejected'),
                ('qualification-consolidated.json', dict(checks=dict.fromkeys(self.f.local['checks'], False)),
                 'qualification_incomplete'),
                ('ci-proof.json', dict(exact_commit_ci_verified=False), 'qualification_incomplete'),
                ('ci-proof.json', dict(branch='feature'), 'plan_rejected'),
                ('image-verification.json', dict(status='FAIL'), 'plan_rejected'),
                ('image-verification.json', dict(checks=dict(admission.IMAGE_CHECKS, revision='FAIL')),
                 'qualification_incomplete')):
            with self.subTest(name=name, change=change):
                saved = (self.evidence / name).read_bytes()
                self.rewrite(name, **change)
                self.blocked(self.register(), reason)
                self.write(self.evidence / name, saved)
        self.passed(self.register())

    def test_raw_results_must_match(self):
        path, = self.evidence.glob('raw-qualification-*.json')
        self.write(path, b'{}')
        self.blocked(self.register(), 'raw_results_conflict')

    def test_missing_evidence(self):
        for name in admission.NAMES:
            path = self.evidence / name
            saved = path.read_bytes()
            path.unlink()
            self.blocked(self.register(), 'previous_phase_missing')
            self.write(path, saved)

    def test_image_or_tag_gone(self):
        self.docker.tags['dsig-rec-suite:' + self.revision] = ACTIVE_IMAGE
        self.blocked(self.register(), 'local_image_rejected')

    def test_existing_entry_is_never_replaced(self):
        entry = self.registry / self.revision
        entry.mkdir(mode=0o700)
        result = self.register()
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertEqual(list(entry.iterdir()), [])

    def test_crash_before_rename(self):
        with patch.object(admission, 'rename_new', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.register()
        self.assertEqual((self.protected(), list(self.paths.staging.iterdir())), (self.before, []))
        self.passed(self.register())

    def test_crash_after_rename(self):
        def crash():
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.register(after_publish=crash)
        published = self.protected()
        result = self.passed(self.register())
        self.assertTrue(result['already_registered'])
        self.assertEqual(self.protected(), published)

    def test_pointer_change_is_reported(self):
        def change():
            pointer = decode((self.registry / 'active.json').read_bytes())
            self.write(self.registry / 'active.json', canonical(pointer) + b' ')
        self.assertEqual(self.register(after_publish=change)['reason'], 'active_pointer_changed')

    def test_registered_differently(self):
        self.passed(self.register())
        self.rewrite('qualification-consolidated.json', note='x')
        before = self.protected()
        self.assertEqual(self.register()['reason'], 'already_registered_differently')
        self.assertEqual(self.protected(), before)

    def test_candidate_config(self):
        config = dict(services=dict(dsig=dict(image='old:1')), other='x')
        raw = json.dumps(config, indent=3).encode()
        result = admission.candidate_config(raw, 'old:1', 'new:2')
        self.assertEqual(result, raw.replace(b'old:1', b'new:2'))
        for other in (dict(config, other='old:1'), dict(services=dict(dsig=dict(image='z')), other='old:1'),
                      dict(services=dict(dsig=dict(image='z')))):
            with self.assertRaises(admission.Blocked):
                admission.candidate_config(json.dumps(other).encode(), 'old:1', 'new:2')


class CliTests(unittest.TestCase):
    def test_root_required(self):
        spec = importlib.util.spec_from_file_location('rec_admit', ROOT / 'scripts' / 'rec-admit-candidate.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch.object(module.os, 'geteuid', return_value=1000), patch.object(module, 'run') as run, \
                patch('sys.stdout', new=io.StringIO()) as out:
            self.assertEqual(module.main(['register', 'a' * 40]), 1)
        run.assert_not_called()
        self.assertEqual(json.loads(out.getvalue())['reason'], 'root_required')


if __name__ == '__main__':
    unittest.main()
