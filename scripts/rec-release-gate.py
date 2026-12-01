"""REC release gate: GO=0, NO-GO=1, BLOCKED=2. Read-only, no override."""
import argparse
import base64
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import rec_release_gate as gate  # noqa: E402

EXIT = {'GO': 0, 'NO-GO': 1, 'BLOCKED': 2}


def exact(pattern):
    def check(value):
        if not re.fullmatch(pattern, value):
            raise argparse.ArgumentTypeError('exact value required')
        return value
    return check


def write_new(path, raw):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600),
                   'wb') as out:
        out.write(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('evaluate', 'payload'):
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument('--commit', type=exact(gate.SHA), required=True)
        sub.add_argument('--image', type=exact(gate.IMAGE), required=True)
        if name == 'payload':
            sub.add_argument('--control', choices=sorted(gate.SIGNED), required=True)
            sub.add_argument('--report', required=True)
            sub.add_argument('--output', required=True)
        else:
            sub.add_argument('--evidence', required=True)
            sub.add_argument('--repo', default=str(ROOT))
            for option in ('--archive', '--remote-copy', '--offline-ci', '--output-dir'):
                sub.add_argument(option)
    sub = commands.add_parser('assemble', allow_abbrev=False)
    for option in ('--payload', '--signature', '--output'):
        sub.add_argument(option, required=True)
    args = parser.parse_args(argv)
    if args.command == 'payload':
        now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        report = gate.decode(gate.read_file(args.report))
        write_new(args.output, gate.canonical(gate.build_payload(args.control, args.commit, args.image, report, now)))
        return 0
    if args.command == 'assemble':
        signature = base64.b64encode(gate.read_file(args.signature, 64)).decode()
        data = dict(payload=gate.decode(gate.read_file(args.payload)), signature=signature)
        write_new(args.output, gate.canonical(data) + b'\n')
        return 0
    github = gate.Offline(gate.read_file(args.offline_ci)) if args.offline_ci else None
    report = gate.Gate(args.commit, args.image, args.evidence, repo=args.repo, github=github,
                       archive=args.archive, remote_copy=args.remote_copy).evaluate()
    raw = json.dumps(report, sort_keys=True, indent=2).encode() + b'\n'
    if args.output_dir:
        write_new(Path(args.output_dir) / 'release-gate.json', raw)
        write_new(Path(args.output_dir) / 'release-gate.md', gate.markdown(report).encode())
    sys.stdout.buffer.write(raw)
    return EXIT[report['decision']]


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as error:
        print('BLOCKED: ' + type(error).__name__, file=sys.stderr)
        raise SystemExit(2)
