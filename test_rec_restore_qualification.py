"""Real application schema, real encryption, real server processes; synthetic data and keys only."""
import base64
import hashlib
import importlib.util
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

import operations
import rec_offline_row_content as offline
import rec_restored_data_comparison as structure
import rec_restore_qualification as core
import server
from scripts import pra_restore, rec_b2

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('qualify_rec_restore', ROOT / 'scripts' / 'qualify-rec-restore.py')
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)
PDF = b'%PDF-1.4 synthetic-confidential-marker %%EOF'


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        for name in ('local', 'shots', 'work', 'live'):
            (self.root / name).mkdir(mode=0o700)
        self.keys = {k: Fernet.generate_key().decode() for k in cli.KEYS}
        environment = patch.dict(os.environ, self.keys)
        environment.start()
        self.addCleanup(environment.stop)
        self.live = self.root / 'live' / 'requests.sqlite3'
        self.populate()
        self.name = datetime.now(timezone.utc).strftime('dsig-rec-%Y%m%dT%H%M%SZ.dsigbak')
        self.local = self.root / 'local' / self.name
        operations.encrypted_backup(self.live, self.local, self.root / 'dist')
        self.snapshot = self.root / 'shots' / 'snapshot.dsigbak'
        operations.encrypted_backup(self.live, self.snapshot, self.root / 'dist')
        self.remote, self.receipt = None, None

    def populate(self):
        ids = {k: str(uuid.uuid4()) for k in ('mission', 'doc1', 'doc2', 'account', 'request')}
        cipher = Fernet(self.keys['DSIG_DOCUMENT_KEY'].encode())
        with closing(server.connect(self.live)) as db, db:
            for table in ('requests', 'missions', 'documents', 'sessions'):
                self.assertEqual(db.execute('SELECT count(*) FROM ' + table).fetchone(), (0,))
            db.execute('INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES(?,?,?,?,?,?,?)',
                       (ids['request'], 'Test', 'Org', 'x@example.invalid', 'b', 's', 'm'))
            db.execute("INSERT INTO request_events(request_id,previous_status,new_status) VALUES(?,'A','B')",
                       (ids['request'],))
            db.execute('INSERT INTO missions(id,quote_id,opportunity_id,consultant_id,contract_ref,start_date,end_date)'
                       ' VALUES(?,?,?,?,?,?,?)', (ids['mission'], 'q', 'o', 'c', 'r', '2026-01-01', '2026-02-01'))
            for oid, previous, version, data in ((ids['doc1'], None, 1, PDF), (ids['doc2'], ids['doc1'], 2, PDF + b'\n')):
                db.execute('INSERT INTO documents(id,category,entity_id,title,size,sha256,ciphertext,actor)'
                           ' VALUES(?,?,?,?,?,?,?,?)', (oid, 'CONTRAT', ids['mission'], 't', len(data),
                                                      hashlib.sha256(data).hexdigest(), cipher.encrypt(data), 'a'))
                db.execute('INSERT INTO document_history(document_id,previous_id,version) VALUES(?,?,?)',
                           (oid, previous, version))
            db.execute('INSERT INTO sessions VALUES(?,?,?)', ('h' * 64, ids['account'], 9999999999))
            db.execute('INSERT INTO mfa(account_id,secret,enabled) VALUES(?,?,1)',
                       (ids['account'], 'fernet:' + Fernet(self.keys['DSIG_MFA_KEY'].encode()).encrypt(b's').decode()))
            for _ in range(2):
                db.execute("INSERT INTO access_events(actor,action,resource) VALUES('a','X','y')")
            db.execute('CREATE TABLE synthetic_bag(v)')  # no key: exact duplicate rows are legal
            db.executemany('INSERT INTO synthetic_bag VALUES(?)', [('dup',), ('dup',), (None,), (1,), (1.5,), (b'x',)])
            db.execute('CREATE TABLE synthetic_wr(k TEXT PRIMARY KEY,v) WITHOUT ROWID')
            db.execute("INSERT INTO synthetic_wr VALUES('k','v')")
            db.execute('CREATE INDEX synthetic_index ON synthetic_bag(v)')
            db.execute('CREATE VIEW synthetic_view AS SELECT v FROM synthetic_bag')

    def fetch(self):
        source = self.local.read_bytes()

        def transport(args, timeout=600):
            self.assertEqual(args[1:4], ['file', 'download', '--no-progress'])
            self.assertEqual(args[4], 'b2://dsig-backup/' + rec_b2.object_name(self.name))
            time.sleep(0.01)
            Path(args[5]).write_bytes(source)
            return ''
        directory = self.root / ('remote-' + uuid.uuid4().hex)
        self.receipt = cli.download(self.name, directory, b2='/fake/b2', run=transport)
        self.remote = directory / self.name

    def fake(self, key, payload):
        # Never reached by the negative cases; stands in only where the start itself is not under test.
        return dict(sqlite_integrity='PASS', foreign_keys='PASS', health='PASS', ready='PASS', rows_preserved=True,
                    sessions_invalidated=True, tables=1, rows=1), payload

    def qualify(self, **options):
        if self.remote is None:
            self.fetch()
        options.setdefault('keys', self.keys)
        options.setdefault('releases', [('one', self.fake), ('two', self.fake)])
        result = core.qualify(self.remote, self.local, self.snapshot, receipt=self.receipt,
                              temporary_root=self.root / 'work', **options)
        self.assertEqual(list((self.root / 'work').iterdir()), [])
        text = json.dumps(result)
        for secret in list(self.keys.values()) + ['x@example.invalid', 'synthetic-confidential-marker', str(self.root)]:
            self.assertNotIn(secret, text)
        body = {k: v for k, v in result.items() if k != 'evidence_sha256'}
        self.assertEqual(core.digest(body), result['evidence_sha256'])
        self.assertEqual(result['status'] == 'PASS', all(result['checks'].values()) and result['failure'] is None)
        return result

    def blocked(self, code, check=None, **options):
        result = self.qualify(**options)
        self.assertEqual((result['status'], result['failure']), ('BLOCKED', code), result)
        self.assertIsNone(result['rto_seconds'])
        if check:
            self.assertFalse(result['checks'][check])
        return result

    def alter(self, path, sql, *args):
        """Re-encrypt an altered copy, as a faulty backup chain would have produced it."""
        key = Fernet(self.keys['DSIG_BACKUP_KEY'].encode())
        with tempfile.TemporaryDirectory(dir=self.root / 'live') as folder:
            plain = Path(folder) / 'x.sqlite3'
            operations.write_new(plain, operations.decrypt(path.read_bytes(), key))
            with closing(sqlite3.connect(plain)) as db:
                db.execute('PRAGMA foreign_keys=OFF')
                db.execute(sql, args)
                db.commit()
            data = plain.read_bytes()
        # Keep the authenticated timestamp: the defect under test is the content only.
        path.write_bytes(key.encrypt_at_time(data, key.extract_timestamp(path.read_bytes())))


class ContentTests(Case):
    def drift(self, sql, code, entry, check):
        self.alter(self.local, sql)
        result = self.blocked(code, check)
        self.assertIn(entry, result['differences'])
        self.assertTrue(result['checks']['archive_match'])

    def test_one_cell(self):
        self.drift("UPDATE requests SET message='z'", 'row_content_drift', 'rows:requests', 'row_content_equal')

    def test_lost_duplicate(self):
        self.drift("DELETE FROM synthetic_bag WHERE rowid=(SELECT min(rowid) FROM synthetic_bag WHERE v='dup')",
                   'row_count_drift', 'rows:synthetic_bag', 'row_counts_equal')

    def test_duplicate_replaced_at_equal_count(self):
        self.drift("UPDATE synthetic_bag SET v=1 WHERE rowid=(SELECT min(rowid) FROM synthetic_bag WHERE v='dup')",
                   'row_content_drift', 'rows:synthetic_bag', 'row_content_equal')

    def test_text_to_blob(self):
        self.drift("UPDATE synthetic_bag SET v=CAST(v AS BLOB) WHERE v='dup'",
                   'row_content_drift', 'rows:synthetic_bag', 'row_content_equal')

    def test_integer_to_real(self):
        self.drift('UPDATE synthetic_bag SET v=1.0 WHERE v=1', 'row_content_drift', 'rows:synthetic_bag',
                   'row_content_equal')

    def test_null_to_empty(self):
        self.drift("UPDATE synthetic_bag SET v='' WHERE v IS NULL", 'row_content_drift', 'rows:synthetic_bag',
                   'row_content_equal')

    def test_without_rowid(self):
        self.drift("UPDATE synthetic_wr SET v='w'", 'row_content_drift', 'rows:synthetic_wr', 'row_content_equal')

    def test_rowid(self):
        self.drift('UPDATE synthetic_bag SET rowid=999 WHERE v=1', 'row_content_drift', 'rows:synthetic_bag',
                   'row_content_equal')

    def test_missing_application_trigger(self):
        with closing(sqlite3.connect(self.live)) as db:
            triggers = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'")]
        self.assertIn('archived_account_no_reactivation', triggers)
        self.drift('DROP TRIGGER archived_account_no_reactivation', 'schema_drift',
                   'schema:trigger:archived_account_no_reactivation', 'schema_equal')

    def test_missing_index(self):
        self.drift('DROP INDEX synthetic_index', 'schema_drift', 'schema:index:synthetic_index', 'schema_equal')

    def test_missing_view(self):
        self.drift('DROP VIEW synthetic_view', 'schema_drift', 'schema:view:synthetic_view', 'schema_equal')

    def test_user_version(self):
        self.alter(self.local, 'PRAGMA user_version=7')
        self.blocked('schema_drift', 'schema_equal')

    def test_autoincrement_state(self):
        with closing(sqlite3.connect(self.live)) as db, db:
            db.execute('CREATE TABLE synthetic_auto(id INTEGER PRIMARY KEY AUTOINCREMENT)')
            db.execute('INSERT INTO synthetic_auto VALUES(5)')
        for path in (self.local, self.snapshot):
            path.unlink()
            operations.encrypted_backup(self.live, path, self.root / 'dist')
        self.drift("UPDATE sqlite_sequence SET seq=1 WHERE name='synthetic_auto'", 'row_content_drift',
                   'rows:sqlite_sequence', 'row_content_equal')

    def test_foreign_key_violation_on_both_sides(self):
        for path in (self.local, self.snapshot):
            self.alter(path, "INSERT INTO request_events(request_id,previous_status,new_status) VALUES('none','A','B')")
        result = self.blocked('foreign_keys', 'foreign_keys')
        self.assertTrue(result['checks']['sqlite_integrity'])


class DocumentTests(Case):
    def both(self, sql, *args):
        # Same defect on both sides: only opening the documents can reveal it.
        for path in (self.local, self.snapshot):
            self.alter(path, sql, *args)

    def test_missing_document(self):
        self.both('DELETE FROM documents WHERE id=(SELECT document_id FROM document_history WHERE version=1)')
        result = self.blocked('document_missing', 'documents')
        self.assertTrue(result['checks']['row_content_equal'])

    def test_missing_blob(self):
        self.both("UPDATE documents SET ciphertext=X''")
        self.blocked('document_blob_missing', 'documents')

    def test_blob_of_another_document(self):
        self.both('UPDATE documents SET ciphertext=(SELECT ciphertext FROM documents ORDER BY size LIMIT 1)')
        self.blocked('document_integrity', 'documents')

    def test_dangling_entity(self):
        self.both('DELETE FROM missions')
        self.blocked('document_reference', 'documents')

    def test_broken_history(self):
        self.both('UPDATE document_history SET version=9 WHERE version=2')
        self.blocked('document_history', 'documents')

    def test_wrong_or_missing_document_key(self):
        other = dict(self.keys, DSIG_DOCUMENT_KEY=Fernet.generate_key().decode(), DSIG_DOCUMENT_PREVIOUS_KEY='')
        self.blocked('document_unreadable', 'documents', keys=other)
        self.blocked('document_key_missing', 'documents', keys={'DSIG_BACKUP_KEY': self.keys['DSIG_BACKUP_KEY']})

    def test_previous_key_after_rotation(self):
        rotated = dict(self.keys, DSIG_DOCUMENT_KEY=Fernet.generate_key().decode(),
                       DSIG_DOCUMENT_PREVIOUS_KEY=self.keys['DSIG_DOCUMENT_KEY'])
        self.assertEqual(self.qualify(keys=rotated)['documents_verified'], 2)

    def test_mfa_key(self):
        self.blocked('mfa_unreadable', 'mfa_secrets', keys=dict(self.keys, DSIG_MFA_KEY=Fernet.generate_key().decode()))
        self.blocked('mfa_key_missing', 'mfa_secrets', keys=dict(self.keys, DSIG_MFA_KEY=''))


class ArchiveTests(Case):
    def test_wrong_key(self):
        self.blocked('decrypt_remote', 'decrypted', keys=dict(self.keys, DSIG_BACKUP_KEY=Fernet.generate_key().decode()))
        self.blocked('backup_key_invalid', 'decrypted', keys={})

    def test_truncated_and_tampered(self):
        original = self.local.read_bytes()
        middle = len(original) // 2
        flipped = original[:middle] + (b'A' if original[middle:middle + 1] != b'A' else b'B') + original[middle + 1:]
        for data in (original[:-40], flipped):
            # A matching checksum on both sides must not rescue an unreadable archive.
            self.local.write_bytes(data)
            self.fetch()
            result = self.blocked('decrypt_remote', 'decrypted')
            self.assertTrue(result['checks']['archive_match'])

    def test_remote_differs(self):
        self.fetch()
        self.local.write_bytes(self.local.read_bytes()[:-1])
        self.blocked('archive_mismatch', 'archive_match')

    def test_same_file(self):
        self.fetch()
        self.remote = self.local
        self.blocked('same_file', 'independent_files')

    def test_snapshot_is_the_archive(self):
        self.snapshot.write_bytes(self.local.read_bytes())
        self.blocked('same_file', 'independent_files')

    def test_copy_in_the_same_directory(self):
        self.fetch()
        (self.root / 'local' / 'x').write_bytes(b'')
        self.remote = self.root / 'local' / 'copy.dsigbak'
        shutil.copy(self.local, self.remote)
        self.remote.chmod(0o600)
        self.blocked('same_file', 'independent_files')

    def test_hardlink_symlink_and_permissions(self):
        self.fetch()
        real = self.remote
        link = self.root / 'link.dsigbak'
        os.link(real, link)
        self.blocked('unsafe_input_remote')
        link.unlink()
        link.symlink_to(real)
        self.remote = link
        self.blocked('unsafe_input_remote')
        self.remote = real
        real.chmod(0o644)
        self.blocked('unsafe_input_remote')

    def test_renamed_older_archive(self):
        stamp = datetime.now(timezone.utc) + timedelta(minutes=3)
        self.name = stamp.strftime('dsig-rec-%Y%m%dT%H%M%SZ.dsigbak')
        self.local = self.local.rename(self.local.parent / self.name)
        self.fetch()
        with patch.object(core, 'check_receipt', return_value=1.0):
            self.blocked('archive_name_time', 'timestamps')

    def test_snapshot_older_than_archive(self):
        key = Fernet(self.keys['DSIG_BACKUP_KEY'].encode())
        plain = key.decrypt(self.snapshot.read_bytes())
        self.snapshot.write_bytes(key.encrypt_at_time(plain, int(time.time()) - 3600))
        self.blocked('snapshot_time', 'timestamps')

    def test_rpo_is_measured(self):
        key = Fernet(self.keys['DSIG_BACKUP_KEY'].encode())
        plain = key.decrypt(self.snapshot.read_bytes())
        self.name = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime('dsig-rec-%Y%m%dT%H%M%SZ.dsigbak')
        self.local = self.local.rename(self.local.parent / self.name)
        stamp = rec_b2.archive_time(self.name)
        self.local.write_bytes(key.encrypt_at_time(plain, int(stamp.timestamp()) + 60))
        result = self.qualify()
        self.assertEqual(result['status'], 'PASS', result)
        expected = key.extract_timestamp(self.snapshot.read_bytes()) - stamp.timestamp()
        self.assertEqual(result['rpo_seconds'], expected)
        self.assertGreaterEqual(expected, 7199)
        self.assertEqual(self.qualify(max_rpo=3600)['failure'], 'objectives_exceeded')
        self.assertEqual(self.qualify(max_rto=0)['failure'], 'objectives_exceeded')

    def test_receipt(self):
        self.fetch()
        good = self.receipt
        for change in (dict(sha256='0' * 64), dict(object='rec/x'), dict(duration_seconds=0.0), dict(extra=1)):
            body = {k: v for k, v in dict(good, **change).items() if k != 'receipt_sha256'}
            self.receipt = dict(body, receipt_sha256=core.digest(body))
            self.assertEqual(self.qualify()['status'], 'BLOCKED')
        self.receipt = dict(good, duration_seconds=5.0)
        self.blocked('receipt_digest', 'download_receipt')
        self.receipt = None
        self.blocked('receipt_schema', 'download_receipt')

    def test_checksum_alone_never_passes(self):
        result = self.blocked('two_distinct_releases_required', releases=[])
        self.assertEqual(result['archive_sha256'], result['remote_archive_sha256'])
        self.blocked('two_distinct_releases_required', releases=[('one', self.fake)] * 2)

    def test_incomplete_start_report(self):
        def unhealthy(key, payload):
            report, data = self.fake(key, payload)
            return dict(report, ready='FAIL'), data
        self.blocked('application_start', 'application_start', releases=[('one', self.fake), ('two', unhealthy)])

    def test_input_replaced_during_run(self):
        def replace(key, payload):
            self.snapshot.write_bytes(b'other')
            return self.fake(key, payload)
        result = self.qualify(releases=[('one', self.fake), ('two', replace)])
        self.assertEqual((result['status'], result['checks']['inputs_stable']), ('BLOCKED', False))

    def test_evidence_tampering(self):
        result = self.qualify()
        sha = result['archive_sha256']
        self.assertTrue(core.verify_evidence(result, archive_sha256=sha))
        self.assertFalse(core.verify_evidence(result, archive_sha256='0' * 64))
        self.assertFalse(core.verify_evidence(dict(result, rpo_seconds=0.5), archive_sha256=sha))
        body = {k: v for k, v in result.items() if k != 'evidence_sha256'}
        body['checks'] = dict(body['checks'], documents=False)
        self.assertFalse(core.verify_evidence(dict(body, evidence_sha256=core.digest(body)), archive_sha256=sha))

    def test_crash_cleans_plaintext(self):
        seen = []

        def crash(key, payload):
            seen.extend((self.root / 'work').rglob('*.sqlite3'))
            raise SystemExit(143)
        with self.assertRaises(SystemExit):
            self.qualify(releases=[('one', crash), ('two', crash)])
        self.assertTrue(seen)
        self.assertEqual(list((self.root / 'work').iterdir()), [])


class ReleaseTests(Case):
    def release(self, name, change=lambda source: source):
        root = self.root / name
        root.mkdir()
        for path in ROOT.glob('*.py'):
            if not path.name.startswith('test_'):
                shutil.copy(path, root / path.name)
        (root / 'server.py').write_text(change((root / 'server.py').read_text(encoding='utf-8')), encoding='utf-8')
        return root

    MARK = '    with connect():\n        pass\n'

    def patched(self, name, statement):
        return self.release(name, lambda s: s.replace(
            self.MARK, '    with connect() as db:\n        db.execute("' + statement + '")\n'))

    def pair(self, second):
        return cli.releases([self.release('old'), second], [], self.root / 'work')

    def test_two_releases_and_rollback(self):
        releases = self.pair(self.patched('new', 'CREATE TABLE IF NOT EXISTS added(v)'))
        result = self.qualify(releases=releases)
        self.assertEqual(result['status'], 'PASS', result)
        self.assertTrue(core.verify_evidence(result, archive_sha256=result['archive_sha256']))
        self.assertEqual((result['documents_verified'], result['mfa_secrets_verified']), (2, 1))
        self.assertEqual([r['release'] for r in result['releases']], [i for i, _ in releases])
        self.assertEqual(result['rto_seconds'],
                         sum(result['durations'][k] for k in ('download', 'decrypt', 'verify', 'start')))
        self.assertTrue(all(v > 0 for v in result['durations'].values()))

    def test_release_that_cannot_start(self):
        self.blocked('error_ValueError', 'application_start',
                     releases=self.pair(self.patched('broken', 'SELECT * FROM absent')))

    def test_release_that_loses_rows(self):
        self.blocked('error_ValueError', 'application_start',
                     releases=self.pair(self.patched('lossy', "DELETE FROM synthetic_bag WHERE v='dup'")))

    def test_release_that_changes_types(self):
        self.blocked('error_ValueError', 'application_start',
                     releases=self.pair(self.patched('typed', 'UPDATE synthetic_bag SET v=CAST(v AS BLOB)')))

    def test_release_that_drops_a_column(self):
        self.blocked('error_ValueError', 'application_start',
                     releases=self.pair(self.patched('dropped', 'ALTER TABLE synthetic_wr DROP COLUMN v')))

    def test_same_release_twice_rejected(self):
        self.blocked('two_distinct_releases_required', releases=self.pair(self.release('copy')))

    def arguments(self, output):
        self.fetch()
        receipt = self.remote.parent / 'download.json'
        return [sys.executable, '-B', str(ROOT / 'scripts' / 'qualify-rec-restore.py'), 'run',
                '--remote', str(self.remote), '--receipt', str(receipt), '--local', str(self.local),
                '--snapshot', str(self.snapshot), '--work-dir', str(self.root / 'work'), '--output', str(output)]

    def test_cli(self):
        output = self.root / 'evidence.json'
        command = self.arguments(output)
        for root in (self.release('old'), self.patched('new', 'CREATE TABLE IF NOT EXISTS added(v)')):
            command += ['--app-root', str(root)]
        run = subprocess.run(command, capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        evidence = json.loads(output.read_text())
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        self.assertTrue(core.verify_evidence(evidence, archive_sha256=rec_b2.sha256(self.local)))
        for secret in self.keys.values():
            self.assertNotIn(secret, run.stdout + run.stderr)
        self.assertEqual(subprocess.run(command, capture_output=True, timeout=60).returncode, 1)
        self.assertEqual(json.loads(output.read_text()), evidence)

    def test_sigterm_cleans_plaintext_and_processes(self):
        output = self.root / 'evidence.json'
        command = self.arguments(output)
        # Hangs after having opened the restored database.
        for name in ('slow1', 'slow2'):
            root = self.release(name, lambda s: s.replace(self.MARK, '    time.sleep(600)\n# ' + name + '\n'))
            command += ['--app-root', str(root)]
        child = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 60
            while not list((self.root / 'work').glob('*/dsig-pra-*/restored.sqlite3')):
                self.assertLess(time.monotonic(), deadline)
                self.assertIsNone(child.poll())
                time.sleep(0.05)
            child.send_signal(signal.SIGTERM)
            self.assertEqual(child.wait(timeout=30), 143)
        finally:
            child.kill()
            child.wait()
        self.assertEqual(list((self.root / 'work').iterdir()), [])
        self.assertFalse(output.exists())
        remaining = []
        for p in Path('/proc').glob('[0-9]*/cwd'):
            try:
                remaining.append(os.readlink(p))
            except OSError:
                pass
        self.assertFalse([p for p in remaining if p.startswith(str(self.root / 'slow'))])


class DownloadTests(Case):
    def test_failed_download_leaves_nothing(self):
        def broken(args, timeout=600):
            Path(args[5]).write_bytes(b'partial')
            raise rec_b2.Failure('x')
        target = self.root / 'fresh'
        with self.assertRaises(Exception):
            cli.download(self.name, target, b2='/fake', run=broken)
        self.assertFalse(target.exists())

    def test_empty_download_and_existing_directory(self):
        def empty(args, timeout=600):
            Path(args[5]).write_bytes(b'')
        target = self.root / 'fresh'
        with self.assertRaises(rec_b2.Failure):
            cli.download(self.name, target, b2='/fake', run=empty)
        self.assertFalse(target.exists())
        with self.assertRaises(FileExistsError):
            cli.download(self.name, self.root / 'local', b2='/fake', run=empty)
        self.assertTrue(self.local.exists())


class ChainTests(Case):
    def test_backup_of_open_wal_database(self):
        with closing(sqlite3.connect(self.live)) as db:
            self.assertEqual(db.execute('PRAGMA journal_mode=WAL').fetchone(), ('wal',))
            db.execute("INSERT INTO synthetic_bag VALUES('committed in wal')")
            db.commit()
            db.execute("INSERT INTO synthetic_bag VALUES('uncommitted')")
            for path in (self.local, self.snapshot):
                path.unlink()
                with closing(sqlite3.connect(self.live)) as reader:
                    self.assertTrue(Path(str(self.live) + '-wal').stat().st_size)
                operations.encrypted_backup(self.live, path, self.root / 'dist')
            db.rollback()
        result = self.qualify()
        self.assertEqual(result['status'], 'PASS', result)
        restored = self.root / 'live' / 'restored.sqlite3'
        operations.restore_isolated(self.local, restored, self.live, self.root / 'dist')
        with closing(sqlite3.connect(restored)) as db:
            values = [r[0] for r in db.execute("SELECT v FROM synthetic_bag WHERE v LIKE '%committed%'")]
            self.assertEqual(values, ['committed in wal'])
            self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone(), (0,))

    def test_interrupted_write_leaves_no_file(self):
        target = self.root / 'live' / 'partial'
        with patch('operations.os.fsync', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            operations.write_new(target, b'x')
        self.assertFalse(target.exists())

    def pair(self, *statements):
        paths = []
        for number, sql in enumerate(statements):
            path = self.root / 'live' / f'pair{number}.sqlite3'
            path.unlink(missing_ok=True)
            with closing(sqlite3.connect(path)) as db:
                db.executescript(sql)
            path.chmod(0o600)
            paths.append(path)
        return paths

    def test_table_name_hidden_by_like_wildcard(self):
        base = 'CREATE TABLE t(v); CREATE TABLE sqliteXdata(v); INSERT INTO sqliteXdata VALUES(%d);'
        self.assertEqual(offline.review(*self.pair(base % 1, base % 2))['status'], 'BLOCKED')
        self.assertEqual(structure.review(*self.pair(base % 1, (base % 1) + 'INSERT INTO sqliteXdata VALUES(3);')
                                          )['status'], 'BLOCKED')

    def test_invalid_utf8_text_is_compared(self):
        sql = "CREATE TABLE t(v); INSERT INTO t VALUES(CAST(X'%s' AS TEXT));"
        self.assertEqual(offline.review(*self.pair(sql % 'FF', sql % 'FF'))['status'], 'PASS')
        self.assertEqual(offline.review(*self.pair(sql % 'FF', sql % 'FE'))['status'], 'BLOCKED')

    def test_worker_output_is_strict(self):
        self.assertEqual(pra_restore.parse_worker(b'{}\n' + base64.b64encode(b'x') + b'\n'), ({}, b'x'))
        for output in (b'', b'{}\n', b'{}\nbad!\n', b'{}\neA==\nextra\n'):
            with self.assertRaises(ValueError):
                pra_restore.parse_worker(output)

    def test_offsite_refuses_unsafe_archive(self):
        offsite = importlib.util.spec_from_file_location('offsite_chain', ROOT / 'scripts' / 'export-offsite.py')
        module = importlib.util.module_from_spec(offsite)
        offsite.loader.exec_module(module)
        target = self.root / 'mount' / 'dsig-rec'
        target.mkdir(parents=True, mode=0o700)
        other = self.local.with_name('dsig-rec-20260101T000000Z.dsigbak')
        shutil.copy(self.local, other)
        other.chmod(0o644)  # silently skipped before: the export reported PASS without this archive
        real = os.stat

        with patch.object(module.os.path, 'ismount', return_value=True), \
                patch.object(Path, 'stat', lambda p, **k: self.shifted(real(p), p == target)):
            with self.assertRaisesRegex(ValueError, 'Unsafe or empty archive'):
                module.export(self.local.parent, self.root / 'mount', target)
        self.assertEqual(list(target.iterdir()), [])

    @staticmethod
    def shifted(info, other):
        values = list(info)
        values[2] += 1 if other else 0  # st_dev
        return os.stat_result(values)

    def test_backup_script_publishes_one_synced_link(self):
        from test_rec_backup_cli_compatibility import FAKE, SCRIPT
        docker = self.root / 'docker'
        docker.write_text(FAKE)
        docker.chmod(0o700)
        destination = self.root / 'backups'
        destination.mkdir(mode=0o700)
        stale = destination / '.partial.AbCd1234'
        stale.write_bytes(b'killed run')
        sync = self.root / 'sync'
        sync.write_text('#!/bin/sh\necho "$@" >> "$FAKE_ROOT/syncs"\n')
        sync.chmod(0o700)
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ['PATH'], FAKE_ROOT=str(self.root),
                   DSIG_BACKUP_DIR=str(destination), FAKE_MODE='modern')
        run = subprocess.run(['bash', str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        archive, = destination.glob('*.dsigbak')
        self.assertFalse(stale.exists())
        self.assertEqual(archive.stat().st_nlink, 1)
        lines = (self.root / 'syncs').read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn('/.partial.', lines[0])
        self.assertEqual(lines[1], '-- ' + str(destination))


if __name__ == '__main__':
    unittest.main()
