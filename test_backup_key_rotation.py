"""DSIG_BACKUP_KEY rotation on synthetic archives produced by the real backup path."""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

import backup_key_rotation as rotation
import operations
import server

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('rotate_backup_key', ROOT / 'scripts' / 'rotate-backup-key.py')
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


class BackupKeyRotationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.active = self.root / 'active.sqlite3'
        self.served = self.root / 'public'
        self.served.mkdir()
        self.source = self.root / 'archives'
        self.source.mkdir()
        self.target = self.root / 'rotated'
        self.old = Fernet.generate_key().decode()
        self.new = Fernet.generate_key().decode()
        env = patch.dict(os.environ, {'DSIG_BACKUP_KEY': self.old, 'DSIG_ENV': 'DEV'})
        env.start()
        self.addCleanup(env.stop)
        with patch.object(server, 'DB', self.active):
            with closing(server.connect()) as db:
                db.execute("INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES"
                           "('qa','QA','QA','qa@example.invalid','QA','QA','synthetic-rotation-marker')")
                db.commit()
        for name in ('dsig-rec-20261201T021500Z.dsigbak', 'dsig-rec-20261202T021500Z.dsigbak'):
            operations.encrypted_backup(self.active, self.source / name, self.served)
        self.before = {p.name: p.read_bytes() for p in self.source.iterdir()}

    def restore(self, archive, key):
        destination = Path(tempfile.mkdtemp(dir=self.root)) / (archive.name + '.sqlite3')
        operations.restore_isolated(archive, destination, self.active, self.served, key=Fernet(key.encode()))
        with closing(operations.readonly(destination)) as db:
            return db.execute("SELECT message FROM requests WHERE id='qa'").fetchone()[0]

    def test_inventory_reports_dependency_without_secrets(self):
        stranger = self.source / 'dsig-rec-foreign.dsigbak'
        stranger.write_bytes(Fernet(Fernet.generate_key()).encrypt(b'x'))
        result = rotation.inventory(self.source, self.old)
        self.assertEqual(result['summary'], {'archives': 3, 'depend_on_previous_key': 2,
                                             'unreadable_with_previous_key': 1})
        text = json.dumps(result)
        self.assertNotIn(self.old, text)
        self.assertNotIn('synthetic-rotation-marker', text)

    def test_dry_run_writes_nothing(self):
        result = rotation.rewrap(self.source, self.target, self.old, self.new)
        self.assertEqual((result['status'], result['applied'], result['written']), ('PASS', False, 0))
        self.assertFalse(self.target.exists())
        self.assertTrue(all(a['integrity'] and a['schema_current'] for a in result['archives']))

    def test_apply_rewraps_and_preserves_originals(self):
        result = rotation.rewrap(self.source, self.target, self.old, self.new, apply=True)
        self.assertEqual((result['written'], result['source_unchanged']), (2, True))
        self.assertEqual({p.name: p.read_bytes() for p in self.source.iterdir()}, self.before)
        for archive in sorted(self.target.iterdir()):
            original = self.source / archive.name
            self.assertEqual(rotation.token_timestamp(archive.read_bytes()),
                             rotation.token_timestamp(original.read_bytes()))
            self.assertEqual(self.restore(archive, self.new), 'synthetic-rotation-marker')
            with self.assertRaises(ValueError):
                self.restore(archive, self.old)
        self.assertEqual(rotation.verify(self.target, self.new)['status'], 'PASS')
        with self.assertRaises(rotation.RotationError):
            rotation.verify(self.target, self.old)

    def test_refusals_happen_before_any_write(self):
        cases = {
            'keys_identical': (self.source, self.target, self.old, self.old),
            'previous_key_invalid': (self.source, self.target, 'not-a-key', self.new),
            'target_overlaps_source': (self.source, self.source / 'inner', self.old, self.new),
        }
        for code, args in cases.items():
            with self.subTest(code=code):
                with self.assertRaises(rotation.RotationError) as caught:
                    rotation.rewrap(*args, apply=True)
                self.assertEqual(caught.exception.code, code)
        with self.assertRaises(rotation.RotationError) as caught:
            rotation.rewrap(self.source, self.served / 'leak', self.old, self.new, apply=True, served=self.served)
        self.assertEqual(caught.exception.code, 'target_in_public_directory')
        self.target.mkdir()
        (self.target / 'existing').write_bytes(b'')
        with self.assertRaises(rotation.RotationError) as caught:
            rotation.rewrap(self.source, self.target, self.old, self.new, apply=True)
        self.assertEqual(caught.exception.code, 'target_not_empty')
        self.assertEqual({p.name: p.read_bytes() for p in self.source.iterdir()}, self.before)

    def test_one_unreadable_archive_blocks_the_whole_run(self):
        (self.source / 'dsig-rec-foreign.dsigbak').write_bytes(Fernet(Fernet.generate_key()).encrypt(b'x'))
        with self.assertRaises(rotation.RotationError) as caught:
            rotation.rewrap(self.source, self.target, self.old, self.new, apply=True)
        self.assertEqual(caught.exception.code, 'previous_key_refused:dsig-rec-foreign.dsigbak')
        self.assertFalse(self.target.exists())

    def test_corrupted_database_is_refused(self):
        bad = self.source / 'dsig-rec-corrupt.dsigbak'
        bad.write_bytes(Fernet(self.old.encode()).encrypt(b'not a sqlite database' * 50))
        with self.assertRaises(rotation.RotationError):
            rotation.rewrap(self.source, self.target, self.old, self.new)

    def test_non_fernet_file_is_refused(self):
        (self.source / 'dsig-rec-plain.dsigbak').write_bytes(b'plain')
        with self.assertRaises(rotation.RotationError) as caught:
            rotation.inventory(self.source)
        self.assertEqual(caught.exception.code, 'archive_not_fernet')

    def test_token_timestamp_reads_creation_time(self):
        now = int(time.time())
        self.assertEqual(rotation.token_timestamp(Fernet(self.new.encode()).encrypt_at_time(b'x', now)), now)

    def test_cli_takes_keys_from_environment_and_never_prints_them(self):
        out = io.StringIO()
        env = {'DSIG_BACKUP_PREVIOUS_KEY': self.old, 'DSIG_BACKUP_KEY': self.new}
        with patch.dict(os.environ, env), contextlib.redirect_stdout(out):
            code = cli.main(['rewrap', str(self.source), str(self.target), '--apply'])
            self.assertNotIn('DSIG_BACKUP_PREVIOUS_KEY', os.environ)
            self.assertNotIn('DSIG_BACKUP_KEY', os.environ)
        self.assertEqual(code, 0)
        self.assertNotIn(self.old, out.getvalue())
        self.assertNotIn(self.new, out.getvalue())
        self.assertEqual(json.loads(out.getvalue())['written'], 2)

    def test_cli_reports_blocked_with_code(self):
        out = io.StringIO()
        with patch.dict(os.environ, {'DSIG_BACKUP_PREVIOUS_KEY': self.old, 'DSIG_BACKUP_KEY': self.old}), \
                contextlib.redirect_stdout(out):
            code = cli.main(['rewrap', str(self.source), str(self.target)])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue()), {'reason': 'keys_identical', 'scope': 'backup_key_rewrap',
                                                      'status': 'BLOCKED'})

    def test_cli_refuses_keys_as_arguments(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(['rewrap', str(self.source), str(self.target), '--key', self.new])


if __name__ == '__main__':
    unittest.main()
