"""Independent REC restore qualification: the downloaded archive really restores.

Decrypts the remote archive privately, compares it cell by cell with an
encrypted point-in-time snapshot, opens the encrypted documents and MFA
secrets, then starts at least two application releases on disposable copies.
Evidence only: no activation, no authorization, unsigned.
"""
import hashlib
import math
import os
import sqlite3
import subprocess
import tempfile
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

import operations
from documents import TARGETS
from rec_backup_receipt_generation import read_archive
from rec_independent_restore_comparison import fingerprint, review as compare
from rec_isolated_sqlite_integrity import review as integrity
from rec_offline_row_content import measure as content, tables as table_digests
from rec_restored_data_comparison import measure as structure, schema_objects
from rec_transaction_journal import digest
from scripts import rec_b2

SCOPE = 'rec_independent_restore'
RECEIPT_SCOPE = 'rec_b2_independent_download'
CHECKS = ('independent_files', 'download_receipt', 'archive_match', 'decrypted', 'timestamps',
          'sqlite_integrity', 'foreign_keys', 'schema_equal', 'row_counts_equal', 'row_content_equal',
          'documents', 'mfa_secrets', 'native_restore', 'application_start', 'release_roundtrip',
          'objectives', 'inputs_stable', 'temporary_cleaned')
WORKER_PASS = ('sqlite_integrity', 'foreign_keys', 'health', 'ready')
RECEIPT_KEYS = {'schema_version', 'scope', 'archive', 'object', 'sha256', 'size', 'started_at',
                'duration_seconds', 'production_authorized', 'receipt_sha256'}


class Blocked(ValueError):
    """The message is a fixed code, safe to print."""


def utc(value):
    return value.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def require(condition, code):
    if not condition:
        raise Blocked(code)


def make_receipt(name, path, started_at, duration):
    body = dict(schema_version=1, scope=RECEIPT_SCOPE, archive=name, object=rec_b2.object_name(name),
                sha256=rec_b2.sha256(path), size=Path(path).stat().st_size, started_at=utc(started_at),
                duration_seconds=duration, production_authorized=False)
    return dict(body, receipt_sha256=digest(body))


def check_receipt(receipt, name, raw, now):
    require(isinstance(receipt, dict) and set(receipt) == RECEIPT_KEYS, 'receipt_schema')
    require(receipt['receipt_sha256'] == digest({k: v for k, v in receipt.items() if k != 'receipt_sha256'}),
            'receipt_digest')
    require(type(receipt['schema_version']) is int and receipt['schema_version'] == 1
            and receipt['scope'] == RECEIPT_SCOPE and receipt['production_authorized'] is False
            and receipt['archive'] == name and receipt['object'] == rec_b2.object_name(name)
            and receipt['sha256'] == hashlib.sha256(raw).hexdigest() and receipt['size'] == len(raw),
            'receipt_mismatch')
    begun = datetime.strptime(receipt['started_at'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    duration = receipt['duration_seconds']
    require(type(duration) is float and math.isfinite(duration) and duration > 0, 'receipt_duration')
    require(rec_b2.archive_time(name) <= begun <= now + rec_b2.FUTURE_TOLERANCE, 'receipt_time')
    return duration


def verify_documents(db, keys):
    """Every document decrypts to its recorded size and digest, and every reference resolves."""
    rows = db.execute('SELECT id,category,entity_id,size,sha256,ciphertext FROM documents').fetchall()
    ring = [keys.get(k) for k in ('DSIG_DOCUMENT_KEY', 'DSIG_DOCUMENT_PREVIOUS_KEY')]
    cipher = None
    if rows:
        require(bool(ring[0]), 'document_key_missing')
        cipher = MultiFernet([Fernet(k.encode()) for k in ring if k])
    known = {}
    for oid, category, entity, size, sha, token in rows:
        require(type(token) is bytes and bool(token), 'document_blob_missing')
        try:
            data = cipher.decrypt(token)
        except InvalidToken:
            raise Blocked('document_unreadable') from None
        require(len(data) == size and hashlib.sha256(data).hexdigest() == sha, 'document_integrity')
        require(category in TARGETS and db.execute('SELECT 1 FROM ' + TARGETS[category] + ' WHERE id=?',
                                                   (entity,)).fetchone() is not None, 'document_reference')
        known[oid] = (category, entity)
    history = {oid: (previous, version) for oid, previous, version in
               db.execute('SELECT document_id,previous_id,version FROM document_history')}
    for oid, (previous, version) in history.items():
        require(oid in known, 'document_missing')
        if previous is not None:
            require(previous in known and known[previous] == known[oid]
                    and version == history.get(previous, (None, 1))[1] + 1, 'document_history')
    return len(rows)


def verify_mfa(db, keys):
    secrets = [row[0] for row in db.execute('SELECT secret FROM mfa') if row[0].startswith('fernet:')]
    if secrets:
        require(bool(keys.get('DSIG_MFA_KEY')), 'mfa_key_missing')
        cipher = Fernet(keys['DSIG_MFA_KEY'].encode())
        for secret in secrets:
            try:
                cipher.decrypt(secret[7:].encode())
            except InvalidToken:
                raise Blocked('mfa_unreadable') from None
    return len(secrets)


def opened(path):
    db = sqlite3.connect(Path(path).as_uri() + '?mode=ro&immutable=1', uri=True)
    db.execute('PRAGMA trusted_schema=OFF')
    db.execute('PRAGMA query_only=ON')
    db.execute('PRAGMA temp_store=MEMORY')
    return db


def foreign_keys(path):
    with closing(opened(path)) as db:
        return db.execute('PRAGMA foreign_key_check').fetchone() is None


def sound(path):
    with closing(opened(path)) as db:
        return db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]


def differences(a, b):
    left, right = schema_objects(a), schema_objects(b)
    found = ['schema:%s:%s' % key for key in sorted(left.keys() | right.keys()) if left.get(key) != right.get(key)]
    left, right = table_digests(a, rowids=True), table_digests(b, rowids=True)
    found += ['rows:' + name for name in sorted(left.keys() | right.keys()) if left.get(name) != right.get(name)]
    return found[:50]


def started(run, key, payload):
    begin = time.monotonic()
    report, migrated = run(key, payload)
    elapsed = time.monotonic() - begin
    require(all(report.get(k) == 'PASS' for k in WORKER_PASS) and report.get('rows_preserved') is True
            and report.get('sessions_invalidated') is True and bool(migrated), 'application_start')
    return elapsed, migrated, dict(tables=report['tables'], rows=report['rows'])


def compare_databases(restored, reference, checks, result):
    require(sound(restored) and sound(reference), 'sqlite_integrity')
    checks['sqlite_integrity'] = True
    require(foreign_keys(restored) and foreign_keys(reference), 'foreign_keys')
    checks['foreign_keys'] = True
    require(integrity(restored)['status'] == integrity(reference)['status'] == 'PASS', 'sqlite_integrity')
    a, b = structure(restored), structure(reference)
    checks['schema_equal'] = (a['schema_sha256'], a['pragmas']) == (b['schema_sha256'], b['pragmas'])
    checks['row_counts_equal'] = a['counts_sha256'] == b['counts_sha256']
    left, right = content(restored, rowids=True), content(reference, rowids=True)
    result.update(differences=differences(restored, reference), table_count=a['table_count'],
                  row_count=left['row_count'])
    require(checks['schema_equal'], 'schema_drift')
    require(checks['row_counts_equal'], 'row_count_drift')
    proof = compare(restored, reference, expected_source_sha256=fingerprint(restored),
                    expected_target_sha256=fingerprint(reference))
    checks['row_content_equal'] = left == right and proof['status'] == 'PASS'
    require(checks['row_content_equal'], 'row_content_drift')


def start_releases(releases, key, payload, checks, result):
    runs, migrated = [], payload
    for identity, run in releases:
        elapsed, migrated, facts = started(run, key, payload)
        runs.append(dict(release=identity, start_seconds=elapsed, **facts))
    result['releases'] = runs
    checks['application_start'] = True
    # Rollback rehearsal: the first release starts on the database migrated by the last one.
    elapsed, _, _ = started(releases[0][1], key, migrated)
    result['durations'].update(start=max(r['start_seconds'] for r in runs), roundtrip=elapsed)
    checks['release_roundtrip'] = True


def valid_objective(value):
    return value is None or (type(value) in (int, float) and math.isfinite(value) and value >= 0)


def qualify(remote, local, snapshot, *, receipt, keys, releases, temporary_root,
            max_rpo=None, max_rto=None):
    """keys: the DSIG_*_KEY values; releases: [(identity, run(key, payload) -> (report, migrated))]."""
    checks = dict.fromkeys(CHECKS, False)
    result = dict(schema_version=1, scope=SCOPE, status='BLOCKED', archive_sha256=None,
                  remote_archive_sha256=None, created_at=utc(datetime.now(timezone.utc)),
                  rpo_seconds=None, rto_seconds=None, max_rpo_seconds=max_rpo, max_rto_seconds=max_rto,
                  failure=None, durations={}, checks=checks, production_authorized=False,
                  startup_authorized=False, activation_executed=False, signed_attestation=False)
    durations = result['durations']
    directory = None
    try:
        require(valid_objective(max_rpo) and valid_objective(max_rto), 'invalid_objectives')
        now = datetime.now(timezone.utc)
        remote, local, snapshot = Path(remote), Path(local), Path(snapshot)
        owner = os.getuid()
        data = {}
        for label, path in (('remote', remote), ('local', local), ('snapshot', snapshot)):
            try:
                data[label] = read_archive(path, owner)
            except (OSError, ValueError):
                raise Blocked('unsafe_input_' + label) from None
        raw = {k: v[0] for k, v in data.items()}
        result['archive_sha256'] = hashlib.sha256(raw['local']).hexdigest()
        result['remote_archive_sha256'] = hashlib.sha256(raw['remote']).hexdigest()
        result['snapshot_sha256'] = hashlib.sha256(raw['snapshot']).hexdigest()
        require(len({v[1][:2] for v in data.values()}) == 3 and raw['snapshot'] not in (raw['local'], raw['remote'])
                and remote.resolve().parent != local.resolve().parent, 'same_file')
        checks['independent_files'] = True
        require(raw['remote'] == raw['local'], 'archive_mismatch')
        name = local.name
        require(bool(rec_b2.ARCHIVE.fullmatch(name)) and remote.name == name, 'archive_name')
        result['archive'] = name
        checks['archive_match'] = True
        durations['download'] = check_receipt(receipt, name, raw['remote'], now)
        checks['download_receipt'] = True
        require(len(releases) >= 2 and len({identity for identity, _ in releases}) == len(releases),
                'two_distinct_releases_required')
        root = Path(temporary_root).resolve(strict=True)
        try:
            key = Fernet(keys.get('DSIG_BACKUP_KEY', '').encode())
        except (ValueError, TypeError, AttributeError):
            raise Blocked('backup_key_invalid') from None
        with tempfile.TemporaryDirectory(prefix='dsig-restore-qualification-', dir=root) as temporary:
            directory = Path(temporary)
            begin = time.monotonic()
            paths, issued = {}, {}
            for label in ('remote', 'snapshot'):
                try:
                    plain = operations.decrypt(raw[label], key)
                except ValueError:
                    raise Blocked('decrypt_' + label) from None
                issued[label] = datetime.fromtimestamp(key.extract_timestamp(raw[label]), timezone.utc)
                paths[label] = directory / (label + '.sqlite3')
                operations.write_new(paths[label], plain)
            checks['decrypted'] = True
            durations['decrypt'] = time.monotonic() - begin
            stamp = rec_b2.archive_time(name)
            # The Fernet timestamp is authenticated: it unmasks a renamed, older archive.
            require(timedelta(0) <= issued['remote'] - stamp <= timedelta(minutes=10), 'archive_name_time')
            require(issued['remote'] <= issued['snapshot'] <= now + rec_b2.FUTURE_TOLERANCE, 'snapshot_time')
            checks['timestamps'] = True
            result['rpo_seconds'] = (issued['snapshot'] - stamp).total_seconds()
            result.update(archive_created_at=utc(stamp), snapshot_created_at=utc(issued['snapshot']))
            begin = time.monotonic()
            compare_databases(paths['remote'], paths['snapshot'], checks, result)
            with closing(opened(paths['remote'])) as db:
                result['documents_verified'] = verify_documents(db, keys)
                checks['documents'] = True
                result['mfa_secrets_verified'] = verify_mfa(db, keys)
                checks['mfa_secrets'] = True
            native = directory / 'native.sqlite3'
            operations.restore_isolated(remote, native, local, directory / 'served', key=key)
            before, after = (table_digests(p, rowids=True) for p in (paths['remote'], native))
            before.pop('sessions')
            after.pop('sessions')
            with closing(opened(native)) as db:
                require(before == after and foreign_keys(native)
                        and db.execute('SELECT count(*) FROM sessions').fetchone() == (0,), 'native_restore')
            checks['native_restore'] = True
            durations['verify'] = time.monotonic() - begin
            start_releases(releases, keys['DSIG_BACKUP_KEY'], raw['remote'], checks, result)
        checks['temporary_cleaned'] = not directory.exists()
        result['rto_seconds'] = sum(durations[k] for k in ('download', 'decrypt', 'verify', 'start'))
        checks['inputs_stable'] = all(read_archive(p, owner) == data[k] for k, p in
                                      (('remote', remote), ('local', local), ('snapshot', snapshot)))
        checks['objectives'] = ((max_rpo is None or result['rpo_seconds'] <= max_rpo)
                                and (max_rto is None or result['rto_seconds'] <= max_rto))
        require(checks['objectives'], 'objectives_exceeded')
        require(all(checks.values()), 'incomplete')
        result['status'] = 'PASS'
    except Blocked as error:
        result['failure'] = str(error)
    except rec_b2.Failure:
        result['failure'] = 'archive_name'
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError,
            sqlite3.Error, InvalidToken, subprocess.SubprocessError) as error:
        result['failure'] = 'error_' + type(error).__name__
    if directory is not None:
        checks['temporary_cleaned'] = not directory.exists()
    result['evidence_sha256'] = digest(result)
    return result


def verify_evidence(report, *, archive_sha256):
    """Recheck an evidence document; integrity only, not authenticity."""
    try:
        body = {k: v for k, v in report.items() if k != 'evidence_sha256'}
        return (digest(body) == report['evidence_sha256'] and report['scope'] == SCOPE
                and type(report['schema_version']) is int and report['schema_version'] == 1
                and report['status'] == 'PASS' and report['production_authorized'] is False
                and report['archive_sha256'] == report['remote_archive_sha256'] == archive_sha256
                and set(report['checks']) == set(CHECKS) and all(v is True for v in report['checks'].values())
                and len(report['releases']) >= 2 and report['differences'] == [])
    except (KeyError, TypeError, AttributeError, ValueError):
        return False
