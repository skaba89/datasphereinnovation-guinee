#!/usr/bin/env python3
"""REC candidate admission, one explicit phase per call (see docs/REC_CANDIDATE_ADMISSION.md).

  load          verify the CI image artifact, docker load it, tag dsig-rec-suite:<sha>
  prove-ci      ci-proof.json from authenticated GitHub REST facts
  verify-image  image-verification.json from a checkout of the exact commit
  qualify       qualification-consolidated.json from real isolated runs
  register      registry entry QUALIFIED_INACTIVE; active.json is never written

Secrets are prompted without echo (or read from DSIG_GITHUB_TOKEN / DSIG_BACKUP_KEY), never arguments.
"""
import argparse
import getpass
import importlib.util
import json
import os
import re
import signal
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import rec_candidate_admission as admission  # noqa: E402


def secret(name, label):
    return os.environ.pop(name, None) or getpass.getpass(label + ' (not echoed): ')


def verifier(checkout, commit, image):
    spec = importlib.util.spec_from_file_location('verify_prod_image', ROOT / 'scripts' / 'verify-prod-image.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    previous = os.getcwd()
    os.chdir(checkout)  # the source manifest is read from the current git checkout
    try:
        return module.verify(commit, image, qualification_local=True, require_revision=True)
    finally:
        os.chdir(previous)


def stop(number, _frame):
    raise SystemExit(128 + number)


def positive(value):
    if not re.fullmatch(r'[1-9][0-9]{0,18}', value):
        raise argparse.ArgumentTypeError('positive integer required')
    return int(value)


def run(args):
    if args.phase == 'load':
        from rec_ci_evidence_orchestration import review
        ci = review(secret('DSIG_GITHUB_TOKEN', 'GitHub token'), commit=args.commit,
                    run_id=args.run_id, attempt=args.attempt)
        return admission.load(args.commit, args.artifact, ci)
    if args.phase == 'prove-ci':
        from rec_ci_readonly_client import retrieve
        token = secret('DSIG_GITHUB_TOKEN', 'GitHub token')
        return admission.prove_ci(args.commit, lambda **expected: retrieve(token, **expected))
    if args.phase == 'verify-image':
        return admission.verify_image(args.commit, args.checkout, verifier)
    if args.phase == 'qualify':
        return admission.qualify(args.commit, args.checkout, args.backup, secret('DSIG_BACKUP_KEY', 'Backup key'))
    return admission.register(args.commit)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='phase', required=True)
    phases = {}
    for name in ('load', 'prove-ci', 'verify-image', 'qualify', 'register'):
        phases[name] = sub.add_parser(name)
        phases[name].add_argument('commit')
    phases['load'].add_argument('--artifact', required=True, type=Path, help='private directory: manifest.json, image.tar.gz')
    phases['load'].add_argument('--run-id', required=True, type=positive)
    phases['load'].add_argument('--attempt', required=True, type=positive)
    for name in ('verify-image', 'qualify'):
        phases[name].add_argument('--checkout', required=True, type=Path, help='root-owned clean checkout of the commit')
    phases['qualify'].add_argument('--backup', required=True, type=Path, help='encrypted archive (root, 0600)')
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        result = admission.blocked(args.phase, admission.Blocked('root_required'))
    else:
        os.umask(0o077)
        for number in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, stop)
        # Only the local engine, whatever the caller's Docker context.
        os.environ['DOCKER_HOST'] = 'unix:///var/run/docker.sock'
        os.environ.pop('DOCKER_CONTEXT', None)
        os.environ['GIT_CONFIG_NOSYSTEM'] = '1'
        result = run(args)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
