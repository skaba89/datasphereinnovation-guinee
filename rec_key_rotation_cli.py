"""Operator CLI of the REC backup key rotation. Root only; each phase is explicit and single-shot.

No phase takes, prompts for or prints a key: they are already sealed in the prepared registry.
"""
import argparse
import json
import os
import sys
from pathlib import Path

from rec_failure_boundary import REASONS
from rec_key_rotation import ERRORS, Rotation
from rec_operational_authority_loader import FILES
from rec_operational_cli import authorities, envelope


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for role in FILES:
        p.add_argument('--%s-pin' % role, required=True)
    p.add_argument('--revocation-head', required=True)
    p.add_argument('--authorities', required=True, type=Path)
    sub = p.add_subparsers(dest='phase', required=True)
    for name in ('status', 'bindings', 'rollback-bindings', 'abort', 'manual', 'archive'):
        sub.add_parser(name)
    q = sub.add_parser('prepare')
    q.add_argument('generation', type=int)
    q.add_argument('--anchor', required=True)
    q.add_argument('--revision', required=True)
    for name in ('activate', 'commit', 'rollback'):
        sub.add_parser(name).add_argument('envelope')
    sub.add_parser('request-rollback').add_argument('reason', choices=sorted(REASONS))
    return p


def arguments(args):
    if args.phase == 'prepare':
        return args.generation, args.anchor, args.revision
    if args.phase == 'request-rollback':
        return args.reason,
    return (envelope(args.envelope),) if hasattr(args, 'envelope') else ()


def main(argv=None):
    args = parser().parse_args(argv)
    result = dict(status='BLOCKED', phase=args.phase, production_authorized=False)
    try:
        if os.geteuid() != 0:
            raise ValueError('root required')
        rotation = Rotation(authorities(args.authorities, {r: getattr(args, r + '_pin') for r in FILES},
                                        args.revocation_head))
        result = getattr(rotation, args.phase.replace('-', '_'))(*arguments(args))
    except ERRORS as error:
        result['reason'] = 'setup_' + type(error).__name__
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
