"""Controlled rotation of DSIG_BACKUP_KEY for encrypted SQLite archives (*.dsigbak).

Nothing here deletes, renames or overwrites an existing archive. ``rewrap`` reads every archive of a
source directory with the previous key and writes a re-encrypted copy, under the same name, into a
new private directory. The original Fernet timestamp is kept (MultiFernet.rotate): the restore
qualification relies on it to unmask a renamed older archive.

Keys are passed as values by the caller and never appear in a result, an exception or a log line.
"""
import base64
import binascii
import hashlib
import os
import sqlite3
import stat
import struct
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

import operations

SUFFIX = '.dsigbak'
FERNET_VERSION = 0x80


class RotationError(ValueError):
    """Refusal with a stable, secret-free code."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def fernet(value, code):
    try:
        return Fernet(value.encode() if isinstance(value, str) else value)
    except (ValueError, TypeError, binascii.Error):
        raise RotationError(code) from None


def keys(previous, current):
    old, new = fernet(previous, 'previous_key_invalid'), fernet(current, 'current_key_invalid')
    if _raw(previous) == _raw(current):
        raise RotationError('keys_identical')
    return old, new


def _raw(value):
    return base64.urlsafe_b64decode(value.encode() if isinstance(value, str) else value)


def token_timestamp(token):
    """Fernet creation time, readable without the key (authenticated once decrypted)."""
    try:
        raw = base64.urlsafe_b64decode(token)
    except (binascii.Error, ValueError):
        raise RotationError('archive_not_fernet') from None
    if len(raw) < 57 or raw[0] != FERNET_VERSION:
        raise RotationError('archive_not_fernet')
    return struct.unpack('>Q', raw[1:9])[0]


def _iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def archives(directory):
    root = Path(directory)
    if not root.is_dir() or root.is_symlink():
        raise RotationError('source_not_directory')
    found = []
    for path in sorted(root.iterdir()):
        if path.name.endswith(SUFFIX):
            if path.is_symlink() or not path.is_file():
                raise RotationError('archive_not_regular_file')
            found.append(path)
    return found


def _read(path):
    with path.open('rb') as handle:
        data = handle.read(operations.MAX_ENCRYPTED_BYTES + 1)
    if len(data) > operations.MAX_ENCRYPTED_BYTES:
        raise RotationError('archive_too_large')
    return data


def sqlite_facts(plain):
    """Integrity of a decrypted snapshot, examined in a private temporary file."""
    with tempfile.TemporaryDirectory(prefix='dsig-rotation-') as temp:
        path = Path(temp) / 'snapshot.sqlite3'
        operations.write_new(path, plain)
        try:
            with closing(operations.readonly(path)) as db:
                integrity = db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
                violations = len(db.execute('PRAGMA foreign_key_check').fetchall())
                tables = db.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        except sqlite3.Error:
            raise RotationError('archive_not_sqlite') from None
        return {'integrity': integrity, 'foreign_key_violations': violations, 'tables': tables,
                'schema_current': operations.ready(path)}


def describe(path, old=None):
    token = _read(path)
    entry = {'name': path.name, 'size': len(token), 'sha256': hashlib.sha256(token).hexdigest(),
             'created_at': _iso(token_timestamp(token))}
    if old is not None:
        try:
            old.decrypt(token)
            entry['previous_key'] = 'DECRYPTS'
        except InvalidToken:
            entry['previous_key'] = 'REFUSED'
    return entry


def inventory(directory, previous=None):
    """Which archives depend on the previous key. Read-only."""
    old = fernet(previous, 'previous_key_invalid') if previous else None
    entries = [describe(path, old) for path in archives(directory)]
    summary = {'archives': len(entries)}
    if old is not None:
        summary['depend_on_previous_key'] = sum(e['previous_key'] == 'DECRYPTS' for e in entries)
        summary['unreadable_with_previous_key'] = sum(e['previous_key'] == 'REFUSED' for e in entries)
    return {'scope': 'backup_key_inventory', 'status': 'PASS', 'summary': summary, 'archives': entries}


def _private_target(target, source, served):
    path = Path(target).resolve()
    source = Path(source).resolve()
    if path == source or path.is_relative_to(source) or source.is_relative_to(path):
        raise RotationError('target_overlaps_source')
    if served is not None and path.is_relative_to(Path(served).resolve()):
        raise RotationError('target_in_public_directory')
    if path.exists():
        if path.is_symlink() or not path.is_dir() or any(path.iterdir()):
            raise RotationError('target_not_empty')
        if stat.S_IMODE(path.stat().st_mode) & 0o077 and os.name != 'nt':
            raise RotationError('target_not_private')
    return path


def _rewrap_one(path, old, new):
    token = _read(path)
    created = token_timestamp(token)
    try:
        plain = old.decrypt(token)
    except InvalidToken:
        raise RotationError('previous_key_refused:' + path.name) from None
    if len(plain) > operations.MAX_DB_BYTES:
        raise RotationError('archive_too_large')
    facts = sqlite_facts(plain)
    if not facts['integrity']:
        raise RotationError('archive_integrity:' + path.name)
    rotated = MultiFernet([new, old]).rotate(token)
    # The new archive must stand on its own: new key only, same content, same authenticated time.
    if new.decrypt(rotated) != plain or token_timestamp(rotated) != created:
        raise RotationError('rewrap_mismatch:' + path.name)
    try:
        old.decrypt(rotated)
        raise RotationError('rewrap_still_previous_key:' + path.name)
    except InvalidToken:
        pass
    entry = {'name': path.name, 'created_at': _iso(created),
             'source_sha256': hashlib.sha256(token).hexdigest(),
             'target_sha256': hashlib.sha256(rotated).hexdigest(),
             'plaintext_sha256': hashlib.sha256(plain).hexdigest()}
    entry.update(facts)
    return entry, rotated


def rewrap(source, target, previous, current, apply=False, served=None):
    """Re-encrypt every archive of ``source`` into the new directory ``target``.

    Without ``apply`` everything is decrypted, checked and re-encrypted in memory, nothing is
    written. Any refusal stops the run before the first write: the result is all or nothing.
    """
    old, new = keys(previous, current)
    paths = archives(source)
    if not paths:
        raise RotationError('no_archive')
    destination = _private_target(target, source, served)
    prepared = [_rewrap_one(path, old, new) for path in paths]
    written = 0
    if apply:
        destination.mkdir(mode=0o700, exist_ok=True)
        for entry, rotated in prepared:
            operations.write_new(destination / entry['name'], rotated)
            if hashlib.sha256((destination / entry['name']).read_bytes()).hexdigest() != entry['target_sha256']:
                raise RotationError('write_mismatch:' + entry['name'])
            written += 1
    return {'scope': 'backup_key_rewrap', 'status': 'PASS', 'applied': bool(apply),
            'archives': [entry for entry, _ in prepared], 'written': written,
            'source_unchanged': all(hashlib.sha256(_read(p)).hexdigest() == e['source_sha256']
                                    for p, (e, _) in zip(paths, prepared))}


def verify(directory, current):
    """After rotation: every archive opens with the current key alone and is a sound SQLite file."""
    new = fernet(current, 'current_key_invalid')
    entries = []
    for path in archives(directory):
        token = _read(path)
        try:
            plain = new.decrypt(token)
        except InvalidToken:
            raise RotationError('current_key_refused:' + path.name) from None
        entry = {'name': path.name, 'created_at': _iso(token_timestamp(token)),
                 'sha256': hashlib.sha256(token).hexdigest(),
                 'plaintext_sha256': hashlib.sha256(plain).hexdigest()}
        entry.update(sqlite_facts(plain))
        if not entry['integrity']:
            raise RotationError('archive_integrity:' + path.name)
        entries.append(entry)
    if not entries:
        raise RotationError('no_archive')
    return {'scope': 'backup_key_verify', 'status': 'PASS', 'archives': entries}
