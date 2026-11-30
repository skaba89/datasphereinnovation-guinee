"""Operator CLI of the REC transaction. Root only; each phase is explicit and single-shot."""
import argparse
import json
import os
import sys
from pathlib import Path

from rec_failure_boundary import REASONS
from rec_operational_orchestrator import Authorities, ERRORS, Orchestrator, check_layout
from rec_registry_reader import checked_dir, decode, read_private

AUTHORITY = Path('/etc/dsig-rec/authority')
PREFIXES = dict(rehearsal='rec-authority', operational='rec-operational', business='rec-business')


def authorities(directory, pins, owner=0):
    """Pins come from the operator's independent record and must match the installed files."""
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        checked_dir(fd, owner)
        values = {}
        for role, prefix in PREFIXES.items():
            values[role + '_public'] = read_private(fd, prefix + '-public.raw', owner)
            values[role + '_pin'] = pins[role]
            if read_private(fd, prefix + '-pin.sha256', owner) != pins[role].encode() + b'\n':
                raise ValueError('authority pin')
    finally:
        os.close(fd)
    return Authorities(**values)


def envelope(path, owner=0):
    path = Path(path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        checked_dir(fd, owner)
        return decode(read_private(fd, path.name, owner))
    finally:
        os.close(fd)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    for role in PREFIXES:
        p.add_argument('--%s-pin' % role, required=True)
    sub = p.add_subparsers(dest='phase', required=True)
    for name in ('status', 'backup', 'rehearsal-bindings', 'rollback-bindings', 'abort', 'manual', 'archive'):
        sub.add_parser(name)
    sub.add_parser('prepare').add_argument('target')
    sub.add_parser('approve').add_argument('rehearsal')
    sub.add_parser('operational-bindings').add_argument('rehearsal')
    for name in ('authorize', 'activate'):
        q = sub.add_parser(name)
        q.add_argument('rehearsal')
        q.add_argument('operational')
    for name in ('commit', 'finalize', 'close-rollback'):
        sub.add_parser(name).add_argument('business')
    sub.add_parser('rollback').add_argument('approval')
    sub.add_parser('request-rollback').add_argument('reason', choices=sorted(REASONS))
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    result = dict(status='BLOCKED', phase=args.phase, production_authorized=False)
    try:
        if os.geteuid() != 0:
            raise ValueError('root required')
        check_layout()
        o = Orchestrator(authorities(AUTHORITY, {r: getattr(args, r + '_pin') for r in PREFIXES}))
        method = getattr(o, args.phase.replace('-', '_'))
        values = [getattr(args, k) if k in ('target', 'reason') else envelope(getattr(args, k))
                  for k in ('target', 'reason', 'rehearsal', 'operational', 'business', 'approval') if hasattr(args, k)]
        result = method(*values)
    except ERRORS as error:
        result['reason'] = 'setup_' + type(error).__name__
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
