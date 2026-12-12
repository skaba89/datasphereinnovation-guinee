"""Key generation preparation on synthetic registries: no Docker, no real key, no REC path."""
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

import rec_key_generation as generations
import test_rec_promotion_plan as fixtures
from rec_config_revision import rollback_key_compatible
from rec_config_transition_review import review as forward_review
from rec_operational_journal_contract import prepare as journal, propose
from rec_registry_reader import Registry, sha
from rec_rollback_config_review import review as rollback_review

ME = os.getuid()
raw = fixtures.raw


class Host(unittest.TestCase):
    def setUp(self):
        self.old, self.new, self.document = (Fernet.generate_key().decode() for _ in range(3))
        self.f = fixtures.PromotionPlanTests()
        self.f.setUp()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        names = ('releases', 'lock', 'compose', 'generations', 'retired', 'rehearsal', 'operational')
        for name in names:
            (self.root / name).mkdir(mode=0o700)
        self.write(self.root / 'lock' / 'global.lock', b'')
        self.paths = generations.Paths(registry=self.root / 'releases', lock=self.root / 'lock' / 'global.lock',
                                       compose=self.root / 'compose', generations=self.root / 'generations',
                                       retired=self.root / 'retired',
                                       transactions=(self.root / 'rehearsal', self.root / 'operational'))
        self.configs = {}
        for manifest, config in ((self.f.active, self.f.before), (self.f.candidate, self.f.after)):
            self.register(manifest, config)
        self.pointer = raw(dict(schema_version=1, active_release=self.f.a, previous_release=self.f.b,
                                environment='REC', production_authorized=False))
        self.write(self.root / 'releases' / 'active.json', self.pointer)
        self.installed = self.root / 'compose' / generations.COMPOSE
        self.write(self.installed, self.configs[self.f.a])

    def write(self, path, data):
        path.write_bytes(data)
        path.chmod(0o600)

    def register(self, manifest, config, **environment):
        value = json.loads(config)
        value['services']['dsig']['environment'].update(
            {'DSIG_BACKUP_KEY': self.old, 'DSIG_DOCUMENT_KEY': self.document, **environment})
        config = raw(value)
        m = raw(dict(manifest, configuration_sha256=sha(config)))
        directory = self.root / 'releases' / manifest['release_id']
        directory.mkdir(mode=0o700, exist_ok=True)
        self.write(directory / 'manifest.json', m)
        self.write(directory / 'compose.approved.json', config)
        self.write(directory / 'SHA256SUMS',
                   (sha(config) + '  compose.approved.json\n' + sha(m) + '  manifest.json\n').encode())
        self.configs[manifest['release_id']] = config

    def tree(self, *names):
        return {str(p.relative_to(self.root)): (p.stat().st_mode, p.read_bytes() if p.is_file() else None)
                for name in names for p in sorted((self.root / name).rglob('*'))}

    def prepare(self, key=None):
        before = self.tree('releases', 'compose')
        result = generations.prepare(self.new if key is None else key, paths=self.paths, owner=ME)
        self.assertEqual(self.tree('releases', 'compose'), before, 'the registry in service was modified')
        for flag in generations.FLAGS:
            self.assertIs(result[flag], False)
        text = json.dumps(result)
        for secret in (self.old, self.new, self.document):
            self.assertNotIn(secret, text)
        return result

    def refused(self, reason, key=None):
        before = self.tree('generations')
        self.assertEqual(self.prepare(key).get('reason'), reason)
        self.assertEqual(self.tree('generations'), before)

    def verify(self, done, **changes):
        values = dict(anchor=done['anchor_sha256'], revision_id=done['revision_id'])
        values.update(changes)
        generation = values.pop('generation', 1)
        return generations.verify(generation, paths=self.paths, owner=ME, **values)

    def staged(self):
        return Registry(self.root / 'generations' / 'gen-000001' / 'releases', owner=ME)


class PrepareTests(Host):
    def test_every_release_is_resealed_and_only_the_key_changes(self):
        done = self.prepare()
        self.assertEqual(done['status'], 'PASS', done)
        self.assertEqual(done['releases'], sorted((self.f.a, self.f.b)))
        with self.staged() as store:
            self.assertEqual(store.active()[1], self.pointer)
            self.assertEqual(len(store.inventory()), 2)
            for release, config in self.configs.items():
                manifest, sealed = store.release(release)
                self.assertEqual(sealed, config.replace(self.old.encode(), self.new.encode()))
                self.assertNotIn(self.old.encode(), sealed)
                self.assertIn(self.document.encode(), sealed)
                self.assertEqual(manifest['configuration_sha256'], sha(sealed))

    def test_private_files_only_and_no_key_in_the_revision(self):
        self.prepare()
        root = self.root / 'generations' / 'gen-000001'
        for path in (root, *root.rglob('*')):
            self.assertEqual(path.stat().st_mode & 0o777, 0o700 if path.is_dir() else 0o600, path)
        revision = (root / 'revisions.json').read_bytes()
        for secret in (self.old, self.new, self.document):
            self.assertNotIn(secret.encode(), revision)

    def test_existing_promotion_and_rollback_contracts_accept_the_new_registry(self):
        self.prepare()
        record = journal(transaction_id='a' * 32, source=self.f.a, target=self.f.b, rehearsal_head='d' * 64,
                         evidence_sha256='e' * 64)
        for state in ('AUTHORIZED', 'ACTIVATING'):
            record = propose(record, expected_head=record['head'], state=state, evidence_sha256='f' * 64)
        back = propose(record, expected_head=record['head'], state='ROLLBACK_REQUIRED', evidence_sha256='f' * 64)
        with self.staged() as store:
            self.assertEqual(store.simulate(self.f.b, raw(self.f.local), raw(self.f.ci), self.f.report)['status'],
                             'PASS')
            source, target = store.release(self.f.a), store.release(self.f.b)
        self.assertEqual(forward_review(record, *source, *target, source[1], expected_head=record['head'])['status'],
                         'PASS')
        self.assertEqual(rollback_review(back, *source, *target, target[1], expected_head=back['head'])['status'],
                         'PASS')
        # A rollback inside the new registry keeps the new key; the historical entry would not.
        self.assertTrue(rollback_key_compatible(target[1], source[1]))
        self.assertFalse(rollback_key_compatible(target[1], self.configs[self.f.a]))

    def test_refused_keys(self):
        self.refused('key_unchanged', self.old)
        self.refused('ambiguous_key_reference', self.document)
        for value in ('', 'short', self.new[:-1], self.new + '\n', 12, b'bytes'):
            with self.subTest(kind=type(value).__name__):
                result = generations.prepare(value, paths=self.paths, owner=ME)
                self.assertEqual(result['status'], 'BLOCKED')
                self.assertEqual(os.listdir(self.paths.generations), [])

    def test_key_shared_with_another_variable(self):
        self.register(self.f.candidate, self.f.after, DSIG_DOCUMENT_KEY=self.old)
        self.refused('ambiguous_key_reference')

    def test_release_under_another_key(self):
        self.register(self.f.candidate, self.f.after, DSIG_BACKUP_KEY=Fernet.generate_key().decode())
        self.refused('mixed_key_generation')

    def test_installed_configuration_drift(self):
        self.write(self.installed, self.configs[self.f.b])
        self.refused('installed_configuration_differs')

    def test_open_transaction(self):
        for name in ('rehearsal', 'operational'):
            with self.subTest(name=name):
                path = self.root / name / 'transaction.json'
                self.write(path, b'{}')
                self.refused('transaction_not_archived')
                path.unlink()

    def test_lock_busy(self):
        with generations.rec_registry_cli.exclusive_lock(self.paths.lock, ME):
            self.refused('deployment_lock_busy')

    def test_tampered_registry(self):
        self.write(self.root / 'releases' / self.f.b / 'SHA256SUMS', b'bad')
        self.refused('error_ValueError')

    def test_unsafe_or_missing_generation_directory(self):
        self.paths.generations.chmod(0o755)
        self.refused('error_ValueError')
        self.paths.generations.rmdir()
        self.refused('error_FileNotFoundError')

    def test_existing_generation_is_never_replaced(self):
        self.assertEqual(self.prepare()['status'], 'PASS')
        self.refused('generation_already_prepared', Fernet.generate_key().decode())

    def test_next_generation_after_a_closed_one_and_no_key_comes_back(self):
        self.assertEqual(self.prepare()['generation'], 1)
        # What a closed rotation leaves: the replaced registry, still sealed with the old key.
        (self.paths.generations / 'gen-000001').rename(self.paths.retired / 'gen-000001')
        self.refused('key_already_retired')
        done = self.prepare(Fernet.generate_key().decode())
        self.assertEqual((done['status'], done['generation'], done['directory']), ('PASS', 2, 'gen-000002'))
        self.assertEqual(self.verify(done, generation=2)['status'], 'PASS')

    def test_gap_in_retired_generations(self):
        (self.paths.retired / 'gen-000002').mkdir(mode=0o700)
        self.refused('retired_generation_gap')

    def test_unknown_entry_in_generation_directory(self):
        (self.paths.generations / 'notes').mkdir()
        self.refused('unexpected_generation_entry')

    def test_registry_change_during_staging_publishes_nothing(self):
        real = generations.create_snapshot

        def change(*args, **kwargs):
            self.write(self.root / 'releases' / 'active.json', self.pointer + b'\n')
            return real(*args, **kwargs)
        with patch.object(generations, 'create_snapshot', side_effect=change):
            result = generations.prepare(self.new, paths=self.paths, owner=ME)
        self.assertEqual(result['reason'], 'registry_changed')
        self.assertEqual(os.listdir(self.paths.generations), [])

    def test_failure_at_each_write_leaves_nothing_and_can_be_retried(self):
        real, total = generations.write_private, 2 * 3 + 1
        for stop in range(total):
            calls = []

            def failing(*args):
                calls.append(args)
                if len(calls) > stop:
                    raise OSError('disk full')
                return real(*args)
            with self.subTest(stop=stop), patch.object(generations, 'write_private', side_effect=failing):
                self.assertEqual(self.prepare()['reason'], 'error_OSError')
                self.assertEqual(os.listdir(self.paths.generations), [])
        self.assertEqual(self.prepare()['status'], 'PASS')

    def test_publication_race_keeps_the_other_directory(self):
        real = generations.rename_new

        def race(*args, **kwargs):
            (self.paths.generations / 'gen-000001').mkdir(mode=0o700)
            return real(*args, **kwargs)
        with patch.object(generations, 'rename_new', side_effect=race):
            self.assertEqual(self.prepare()['reason'], 'error_FileExistsError')
        self.assertEqual(os.listdir(self.paths.generations), ['gen-000001'])
        self.assertEqual(os.listdir(self.paths.generations / 'gen-000001'), [])


class VerifyTests(Host):
    def setUp(self):
        super().setUp()
        self.done = self.prepare()
        self.generation = self.root / 'generations' / 'gen-000001'

    def reseal(self, release, change):
        """Rewrite a staged release with self-consistent checksums."""
        directory = self.generation / 'releases' / release
        manifest = json.loads((directory / 'manifest.json').read_bytes())
        config = json.loads((directory / 'compose.approved.json').read_bytes())
        change(manifest, config)
        config = raw(config)
        m = raw(dict(manifest, configuration_sha256=sha(config)))
        self.write(directory / 'manifest.json', m)
        self.write(directory / 'compose.approved.json', config)
        self.write(directory / 'SHA256SUMS',
                   (sha(config) + '  compose.approved.json\n' + sha(m) + '  manifest.json\n').encode())

    def test_nominal_and_read_only(self):
        before = self.tree('releases', 'compose', 'generations')
        result = self.verify(self.done)
        self.assertEqual(result['status'], 'PASS', result)
        self.assertEqual(result['target_configuration_sha256'], self.done['target_configuration_sha256'])
        self.assertEqual(self.tree('releases', 'compose', 'generations'), before)

    def test_independent_record_is_required(self):
        self.assertEqual(self.verify(self.done, anchor='0' * 64)['reason'], 'anchor_mismatch')
        self.assertEqual(self.verify(self.done, revision_id='0' * 64)['reason'], 'revision_chain_rejected')
        self.assertEqual(self.verify(self.done, anchor=None)['reason'], 'invalid_digest')
        self.assertEqual(self.verify(self.done, generation=2)['reason'], 'generation_missing')
        self.assertEqual(self.verify(self.done, generation=True)['reason'], 'invalid_generation')

    def test_other_variable_changed_in_an_inactive_release(self):
        self.reseal(self.f.b, lambda m, c: c['services']['dsig']['environment'].update(DSIG_DOCUMENT_KEY='changed'))
        self.assertEqual(self.verify(self.done)['reason'], 'release_differs')

    def test_historical_key_reintroduced(self):
        self.reseal(self.f.b, lambda m, c: c['services']['dsig']['environment'].update(DSIG_BACKUP_KEY=self.old))
        self.assertEqual(self.verify(self.done)['reason'], 'release_differs')

    def test_manifest_changed(self):
        self.reseal(self.f.b, lambda m, c: m.update(release_name='other'))
        self.assertEqual(self.verify(self.done)['reason'], 'release_differs')

    def test_registry_moved_on_since_preparation(self):
        self.write(self.root / 'releases' / 'active.json', self.pointer + b'\n')
        self.assertEqual(self.verify(self.done)['reason'], 'pointer_differs')

    def test_installed_configuration_drift(self):
        self.write(self.installed, self.configs[self.f.b])
        self.assertEqual(self.verify(self.done)['reason'], 'installed_configuration_differs')

    def test_unexpected_file(self):
        self.write(self.generation / 'extra', b'')
        self.assertEqual(self.verify(self.done)['reason'], 'unexpected_generation_entry')


class CommandTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parent / 'scripts' / 'rec-key-generation.py'
        spec = importlib.util.spec_from_file_location('rec_key_generation_cli', path)
        self.cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.cli)

    def run_cli(self, argv, *, uid=0, tty=True, answers=()):
        out = io.StringIO()
        with patch.object(self.cli.os, 'geteuid', return_value=uid), patch.object(self.cli.sys, 'stdin') as stdin, \
                patch.object(self.cli.new_key, '__defaults__', (lambda _, left=list(answers): left.pop(0),)), \
                patch.object(self.cli.generations, 'prepare', return_value=dict(status='PASS')) as prepare, \
                redirect_stdout(out):
            stdin.isatty.return_value = tty
            code = self.cli.main(argv)
        return code, json.loads(out.getvalue()), prepare

    def test_root_and_terminal_required(self):
        for options, reason in ((dict(uid=1000), 'root_required'), (dict(tty=False), 'terminal_required')):
            code, result, prepare = self.run_cli(['prepare'], **options)
            self.assertEqual((code, result['reason']), (1, reason))
            prepare.assert_not_called()

    def test_key_is_confirmed_and_never_printed(self):
        code, result, prepare = self.run_cli(['prepare'], answers=('secret-a', 'secret-b'))
        self.assertEqual((code, result['reason']), (1, 'keys_do_not_match'))
        self.assertNotIn('secret', json.dumps(result))
        prepare.assert_not_called()
        code, _, prepare = self.run_cli(['prepare'], answers=('secret-a', 'secret-a'))
        self.assertEqual(code, 0)
        prepare.assert_called_once_with('secret-a')

    def test_no_key_argument(self):
        with self.assertRaises(SystemExit), patch('sys.stderr', io.StringIO()):
            self.cli.main(['prepare', '--key', 'secret'])


if __name__ == '__main__':
    unittest.main()
