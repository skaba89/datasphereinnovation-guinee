"""Operator CLI of the REC transaction. Root only; each phase is explicit and single-shot."""
import argparse
import json
import os
import sys
from pathlib import Path

from rec_failure_boundary import REASONS
from rec_operational_orchestrator import Authorities, ERRORS, Orchestrator, check_layout
from rec_operational_authority_loader import FILES, load_all
from rec_registry_reader import checked_dir, decode, read_private


def authorities(directory, pins, revocation_head, owner=0):
    """Pins come from the operator's independent record and must match the installed files."""
    keys = load_all(directory, trusted_rehearsal_pin=pins['rehearsal'], trusted_operational_pin=pins['operational'],
                    trusted_business_pin=pins['business'], owner=owner)
    values = {role + '_public': key for role, key in keys.items()}
    values.update({role + '_pin': pin for role, pin in pins.items()}, revocation_head=revocation_head)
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
    for role in FILES:
        p.add_argument('--%s-pin' % role, required=True)
    p.add_argument('--revocation-head', required=True)
    p.add_argument('--authorities', required=True, type=Path)
    sub = p.add_subparsers(dest='phase', required=True)
    for name in ('status', 'backup', 'rehearsal-bindings', 'rollback-bindings', 'abort', 'manual', 'archive'):
        sub.add_parser(name)
    sub.add_parser('prepare').add_argument('target')
    sub.add_parser('export-backup').add_argument('destination')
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
        o = Orchestrator(authorities(args.authorities, {r: getattr(args, r + '_pin') for r in FILES}, args.revocation_head))
        method = getattr(o, args.phase.replace('-', '_'))
        values = [getattr(args, k) if k in ('target', 'reason', 'destination') else envelope(getattr(args, k))
                  for k in ('target', 'reason', 'destination', 'rehearsal', 'operational', 'business', 'approval') if hasattr(args, k)]
        result = method(*values)
    except ERRORS as error:
        result['reason'] = 'setup_' + type(error).__name__
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
