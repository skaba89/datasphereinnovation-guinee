"""REC registry CLI: read-only audit and evidence simulation, never activation."""
import argparse
import contextlib
import fcntl
import json
import os
import stat
from pathlib import Path

from rec_registry_reader import Registry, read_private, checked_dir, decode

REGISTRY = Path('/etc/dsig-rec/releases')
LOCK = Path('/run/dsig-deployment/global.lock')
EVIDENCE = Path('/etc/dsig-rec/evidence')
FLAGS = dict(activation_authorized=False, activation_executed=False,
             startup_authorized=False, production_authorized=False,
             live_state_verified=False)


@contextlib.contextmanager
def exclusive_lock(path, owner=0):
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        checked_dir(parent, owner)
        fd = os.open(path.name, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != owner
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
                raise ValueError('unsafe lock')
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def evidence(root, target, owner):
    import re
    if not re.fullmatch(r'[0-9a-f]{40}', target):
        raise ValueError('invalid revision')
    parent = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        checked_dir(parent, owner)
        fd = os.open(target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        try:
            checked_dir(fd, owner)
            return (read_private(fd, 'qualification-consolidated.json', owner),
                    read_private(fd, 'ci-proof.json', owner),
                    decode(read_private(fd, 'image-verification.json', owner)))
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def run(action, target=None, *, registry=REGISTRY, lock=LOCK, evidence_root=EVIDENCE, owner=0):
    try:
        with exclusive_lock(lock, owner), Registry(registry, owner=owner) as store:
            entries = store.inventory()
            if action == 'releases':
                result = {'status':'PASS','releases':entries}
            elif action == 'status':
                result = {'status':'PASS','active':next(item for item in entries if item['active'])}
            elif action == 'audit':
                result = {'status':'PASS','registered_releases':len(entries),
                          'active_release':next(item['release_id'] for item in entries if item['active'])}
            elif action in ('qualify','promote'):
                result = store.simulate(target, *evidence(evidence_root, target, owner))
            elif action == 'rollback':
                pointer, _ = store.active()
                result = {'status':'BLOCKED','reason':'rollback_execution_not_implemented',
                          'previous_release':pointer['previous_release']}
            else:
                raise ValueError('unknown action')
            return dict(result, **FLAGS)
    except BlockingIOError:
        return dict(status='BLOCKED', reason='deployment_lock_busy', **FLAGS)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, StopIteration):
        return dict(status='FAIL', reason='registry_or_evidence_invalid', **FLAGS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    for action in ('releases','status','audit','rollback'):
        sub.add_parser(action)
    for action in ('qualify','promote'):
        sub.add_parser(action).add_argument('target')
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        result = dict(status='FAIL', reason='root_required', **FLAGS)
    else:
        result = run(args.action, getattr(args, 'target', None))
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
