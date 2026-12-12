#!/usr/bin/env python3
"""Inactive REC registry sealed with a new DSIG_BACKUP_KEY (see docs/BACKUP_KEY_ROTATION.md, step 6).

  prepare                                        build the next generation, never activated
  verify N --anchor SHA256 --revision SHA256     compare it again with the registry in service

Root only. The new key is prompted twice without echo: never an argument, never an environment
variable, never printed. Neither phase changes the registry in service, the installed Compose file,
a container or an archive.
"""
import argparse
import getpass
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import rec_key_generation as generations  # noqa: E402


def new_key(prompt=getpass.getpass):
    value = prompt('New backup key (not echoed): ')
    generations.need(value == prompt('New backup key, again: '), 'keys_do_not_match')
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='phase', required=True)
    sub.add_parser('prepare')
    check = sub.add_parser('verify')
    check.add_argument('generation', type=int)
    check.add_argument('--anchor', required=True)
    check.add_argument('--revision', required=True)
    args = parser.parse_args(argv)
    try:
        generations.need(os.geteuid() == 0, 'root_required')
        # Without a terminal getpass falls back to an echoed read.
        generations.need(args.phase != 'prepare' or sys.stdin.isatty(), 'terminal_required')
        result = (generations.prepare(new_key()) if args.phase == 'prepare'
                  else generations.verify(args.generation, anchor=args.anchor, revision_id=args.revision))
    except (ValueError, OSError, EOFError) as error:
        result = generations.blocked(args.phase, error)
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
