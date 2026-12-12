"""Prepare a complete REC registry sealed with a new DSIG_BACKUP_KEY, offline.

A registered release seals the backup key inside its Compose bytes, so a key change cannot be an
edit of the installed file: every later transition and rollback would refuse it, or bring the old
key back. This module reseals *every* registered release with the new key in a separate private
directory. Nothing is activated: the registry in service, active.json, the installed Compose file,
containers and archives are only read. Historical entries are never rewritten.

    <root>/gen-000001/releases/{active.json,<sha>/...}   same layout as the registry in service
    <root>/gen-000001/revisions.json                     revision, without any key

No key appears in a result, an exception or a log line.
"""
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path

import rec_registry_cli
from rec_candidate_admission import directory, exists, rename_new, write_private
from rec_config_chain_reader import inspect_chain
from rec_config_chain_snapshot import create_snapshot
from rec_config_revision import KEY, key_bytes, plan
from rec_promotion_plan import manifest_config
from rec_registry_reader import Registry, decode, read_private, sha
from rec_transaction_journal import canonical

COMPOSE = 'compose.rec.approved.json'
NAME = r'gen-([0-9]{6})'
HASH = r'[0-9a-f]{64}'
FLAGS = dict(activation_authorized=False, activation_executed=False, startup_authorized=False,
             production_authorized=False)
ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError, RecursionError)


class Refused(ValueError):
    """The message is a fixed code, safe to print."""


def need(condition, code):
    if not condition:
        raise Refused(code)


@dataclass(frozen=True)
class Paths:
    registry: Path = rec_registry_cli.REGISTRY
    lock: Path = rec_registry_cli.LOCK
    compose: Path = Path('/etc/dsig-rec')
    # Outside the registry (its inventory refuses unknown entries), same filesystem.
    generations: Path = Path('/etc/dsig-rec/key-generations')
    # Registries replaced by a closed rotation, kept intact under their exposed or expired key.
    retired: Path = Path('/etc/dsig-rec/key-generations-retired')
    transactions: tuple = (Path('/var/lib/dsig-rec-transaction/rehearsal'),
                           Path('/var/lib/dsig-rec-transaction/operational'))


def blocked(phase, error):
    reason = str(error) if isinstance(error, Refused) else 'error_' + type(error).__name__
    if isinstance(error, BlockingIOError):
        reason = 'deployment_lock_busy'
    return dict(status='BLOCKED', phase=phase, reason=reason, **FLAGS)


def reseal(manifest, raw, old, new):
    """Approved bytes and manifest of one release with only DSIG_BACKUP_KEY replaced."""
    before, after = old.encode(), new.encode()
    expected = decode(raw)
    need(expected['services']['dsig']['environment'][KEY] == old, 'mixed_key_generation')
    # One occurrence only: a key shared with another variable is not a key this rotation may change.
    need(raw.count(before) == 1 and raw.count(after) == 0, 'ambiguous_key_reference')
    result = raw.replace(before, after)
    expected['services']['dsig']['environment'][KEY] = new
    need(decode(result) == expected, 'ambiguous_key_reference')
    sealed = dict(manifest, configuration_sha256=sha(result))
    manifest_config(sealed, result)
    return sealed, result


def snapshot(store):
    """Everything the registry holds, read twice so that a concurrent change is refused."""
    def read():
        pointer, raw = store.active()
        return pointer, raw, {e['release_id']: store.release(e['release_id']) for e in store.inventory()}
    first = read()
    need(read() == first, 'registry_changed')
    return first


def no_open_transaction(paths, owner):
    for path in paths.transactions:
        with directory(path, owner) as fd:
            need(not os.listdir(fd), 'transaction_not_archived')


def numbers(fd):
    found = [re.fullmatch(NAME, name) for name in os.listdir(fd)]
    need(all(found), 'unexpected_generation_entry')
    return sorted(int(m.group(1)) for m in found)


def write_tree(fd, pointer_raw, releases):
    os.mkdir('releases', 0o700, dir_fd=fd)
    root = os.open('releases', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
    try:
        for release, (manifest, config) in releases.items():
            os.mkdir(release, 0o700, dir_fd=root)
            child = os.open(release, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root)
            try:
                raw = canonical(manifest)
                write_private(child, 'compose.approved.json', config)
                write_private(child, 'manifest.json', raw)
                write_private(child, 'SHA256SUMS', (sha(config) + '  compose.approved.json\n'
                                                    + sha(raw) + '  manifest.json\n').encode())
                os.fsync(child)
            finally:
                os.close(child)
        write_private(root, 'active.json', pointer_raw)
        os.fsync(root)
    finally:
        os.close(root)
    os.fsync(fd)


def remove_tree(fd, name):
    """Only the private directory this call created, under its random name."""
    child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
    try:
        for entry in os.listdir(child):
            try:
                os.unlink(entry, dir_fd=child)
            except IsADirectoryError:
                remove_tree(child, entry)
    finally:
        os.close(child)
    os.rmdir(name, dir_fd=fd)


def compare(source, staged, old, new):
    """The staged registry is the source registry with the key replaced, and nothing else."""
    need(staged[:2] == source[:2], 'pointer_differs')
    need(staged[2] == {k: reseal(*v, old, new) for k, v in source[2].items()}, 'release_differs')


def backup_key(raw):
    return decode(raw)['services']['dsig']['environment'][KEY]


def retired_generations(paths, owner, new_key):
    """Number of closed generations; a key that was ever in service can never come back."""
    with directory(paths.retired, owner) as fd:
        found = numbers(fd)
    need(found == list(range(1, len(found) + 1)), 'retired_generation_gap')
    for number in found:
        with Registry(paths.retired / ('gen-%06d' % number) / 'releases', owner=owner) as store:
            config = store.release(store.active()[0]['active_release'])[1]
        need(key_bytes(backup_key(config)) != key_bytes(new_key), 'key_already_retired')
    return len(found)


def prepare(new_key, *, paths=Paths(), owner=0):
    """Publish the next generation, inactive. Create-only: an existing generation is never replaced."""
    try:
        key_bytes(new_key)
        with rec_registry_cli.exclusive_lock(paths.lock, owner), Registry(paths.registry, owner=owner) as store, \
                directory(paths.compose, owner) as compose, directory(paths.generations, owner) as root:
            no_open_transaction(paths, owner)
            source = snapshot(store)
            manifest, config = source[2][source[0]['active_release']]
            installed = read_private(compose, COMPOSE, owner)
            need(installed == config, 'installed_configuration_differs')
            old = backup_key(config)
            need(key_bytes(old) != key_bytes(new_key), 'key_unchanged')
            existing = numbers(root)
            # A single pending generation: its activation (or reviewed removal) comes first.
            need(not existing, 'generation_already_prepared')
            generation = retired_generations(paths, owner, new_key) + 1
            releases = {k: reseal(*v, old, new_key) for k, v in source[2].items()}
            target = releases[source[0]['active_release']]
            revision = plan(manifest, config, target[1], installed_raw=installed, generation=generation,
                            expected_source_sha256=sha(config), expected_target_sha256=sha(target[1]))
            need(revision['status'] == 'PASS', 'revision_rejected')
            entries = [dict(revision_id=revision['revision_id'], revision=revision['revision'])]
            name, temporary = 'gen-%06d' % generation, '.staging-' + secrets.token_hex(16)
            os.mkdir(temporary, 0o700, dir_fd=root)
            try:
                staging = paths.generations / temporary
                with directory(staging, owner) as fd:
                    write_tree(fd, source[1], releases)
                    create_snapshot(staging, anchor_hash=sha(config), anchor_generation=generation - 1,
                                    entries=entries, owner=owner)
                with Registry(staging / 'releases', owner=owner) as staged:
                    compare(source, snapshot(staged), old, new_key)
                need(snapshot(store) == source and read_private(compose, COMPOSE, owner) == installed,
                     'registry_changed')
                no_open_transaction(paths, owner)
                rename_new(temporary, name, source_fd=root, target_fd=root)
                os.fsync(root)
            finally:
                if exists(root, temporary):
                    remove_tree(root, temporary)
            return dict(status='PASS', phase='prepare', generation=generation, directory=name,
                        releases=sorted(releases), active_release=source[0]['active_release'],
                        anchor_sha256=sha(config), revision_id=revision['revision_id'],
                        target_configuration_sha256=sha(target[1]), **FLAGS)
    except ERRORS as error:
        return blocked('prepare', error)


def inspect(store, compose, root, generation, *, anchor, revision_id, paths, owner):
    """(registry in service, prepared registry) once every relation between them has been checked."""
    need(type(generation) is int and 1 <= generation < 10**6, 'invalid_generation')
    need(all(type(v) is str and re.fullmatch(HASH, v) for v in (anchor, revision_id)), 'invalid_digest')
    need(generation in numbers(root), 'generation_missing')
    source = snapshot(store)
    manifest, config = source[2][source[0]['active_release']]
    need(sha(config) == anchor, 'anchor_mismatch')
    installed = read_private(compose, COMPOSE, owner)
    need(installed == config, 'installed_configuration_differs')
    path = paths.generations / ('gen-%06d' % generation)
    with directory(path, owner) as fd:
        need(set(os.listdir(fd)) == {'releases', 'revisions.json'}, 'unexpected_generation_entry')
    chain = inspect_chain(path, anchor_hash=anchor, anchor_generation=generation - 1,
                          expected_revision_id=revision_id, expected_generation=generation, owner=owner)
    need(chain['status'] == 'PASS', 'revision_chain_rejected')
    with Registry(path / 'releases', owner=owner) as staged:
        found = snapshot(staged)
    target = found[2][source[0]['active_release']][1]
    compare(source, found, backup_key(config), backup_key(target))
    revision = plan(manifest, config, target, installed_raw=installed, generation=generation,
                    expected_source_sha256=anchor, expected_target_sha256=chain['head_config_sha256'])
    need(revision['status'] == 'PASS' and revision['revision_id'] == revision_id, 'revision_rejected')
    return source, found


def verify(generation, *, anchor, revision_id, paths=Paths(), owner=0):
    """Re-check a prepared generation against the registry in service.

    ``anchor`` and ``revision_id`` come from the operator's record kept off the host.
    """
    try:
        with rec_registry_cli.exclusive_lock(paths.lock, owner), Registry(paths.registry, owner=owner) as store, \
                directory(paths.compose, owner) as compose, directory(paths.generations, owner) as root:
            source, found = inspect(store, compose, root, generation, anchor=anchor, revision_id=revision_id,
                                    paths=paths, owner=owner)
            active = source[0]['active_release']
            return dict(status='PASS', phase='verify', generation=generation, releases=sorted(found[2]),
                        active_release=active, revision_id=revision_id,
                        target_configuration_sha256=sha(found[2][active][1]), **FLAGS)
    except ERRORS as error:
        return blocked('verify', error)
