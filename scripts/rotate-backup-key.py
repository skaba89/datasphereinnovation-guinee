#!/usr/bin/env python3
"""DSIG_BACKUP_KEY rotation, one explicit phase per call (see docs/BACKUP_KEY_ROTATION.md).

  inventory DIR              which archives depend on the previous key (read-only)
  rewrap SRC DST [--apply]   re-encrypt every archive of SRC into the new private DST
                             (dry run without --apply; SRC is never modified)
  verify DIR                 every archive opens with the current key alone

Keys are read from DSIG_BACKUP_PREVIOUS_KEY / DSIG_BACKUP_KEY, removed from the environment at once,
or prompted without echo. They are never accepted as arguments and never printed.
"""
import argparse
import getpass
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import backup_key_rotation as rotation  # noqa: E402


def secret(name, label):
    return os.environ.pop(name, None) or getpass.getpass(label + ' (not echoed): ')


def run(args):
    if args.phase == 'inventory':
        previous = secret('DSIG_BACKUP_PREVIOUS_KEY', 'Previous backup key') if args.with_previous_key else None
        return rotation.inventory(args.directory, previous)
    if args.phase == 'rewrap':
        previous = secret('DSIG_BACKUP_PREVIOUS_KEY', 'Previous backup key')
        current = secret('DSIG_BACKUP_KEY', 'New backup key')
        return rotation.rewrap(args.source, args.target, previous, current, apply=args.apply,
                               served=ROOT / 'dist')
    return rotation.verify(args.directory, secret('DSIG_BACKUP_KEY', 'Current backup key'))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='phase', required=True)
    inventory = sub.add_parser('inventory')
    inventory.add_argument('directory', type=Path)
    inventory.add_argument('--with-previous-key', action='store_true',
                           help='also test which archives the previous key opens')
    rewrap = sub.add_parser('rewrap')
    rewrap.add_argument('source', type=Path)
    rewrap.add_argument('target', type=Path, help='new or empty private directory')
    rewrap.add_argument('--apply', action='store_true', help='write the re-encrypted copies')
    verify = sub.add_parser('verify')
    verify.add_argument('directory', type=Path)
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        result = run(args)
    except rotation.RotationError as exc:
        result = {'scope': 'backup_key_' + args.phase, 'status': 'BLOCKED', 'reason': exc.code}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
