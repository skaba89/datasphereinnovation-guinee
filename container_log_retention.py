"""Read-only Docker log retention audit. Never edit daemon-owned files.

Docker rotation bounds size, not age. Counts are records returned by docker logs,
not proof of complete history or enforcement of a retention policy.
"""
import argparse
import datetime as dt
import re
import subprocess
import sys

NAME = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}')


def count_old(container, cutoff):
    # Docker's supported API, via CLI. Do not expose payloads or daemon errors.
    # stdout and stderr contain the two log streams; a nonzero exit is a failure.
    result = subprocess.run(
        ['docker', 'logs', '--timestamps', '--until', cutoff.isoformat(), container],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=60)
    # Multiline log messages may span lines; count timestamped lines only.
    timestamp = re.compile(rb'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z ')
    return sum(bool(timestamp.match(line)) for stream in (result.stdout, result.stderr)
               for line in stream.splitlines())


def run(containers, days, apply, now=None, reader=count_old):
    if apply:
        raise ValueError('direct Docker log mutation is disabled; use a qualified retention backend')
    if type(days) is not int or days < 1:
        raise ValueError('days must be a positive integer')
    if (not isinstance(containers, (list, tuple)) or not containers
            or any(not isinstance(c, str) or not NAME.fullmatch(c) for c in containers)):
        raise ValueError('invalid container name')
    if len(set(containers)) != len(containers):
        raise ValueError('duplicate container name')
    if now is None:
        now = dt.datetime.now(dt.timezone.utc)
    if not isinstance(now, dt.datetime) or now.utcoffset() is None:
        raise ValueError('timezone required')
    cutoff = now.astimezone(dt.timezone.utc) - dt.timedelta(days=days)
    report = {}
    for container in containers:
        count = reader(container, cutoff)
        if type(count) is not int or count < 0:
            raise ValueError('invalid audit count')
        report[container] = count
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--days', type=int, default=365)
    parser.add_argument('--apply', action='store_true', help='disabled: fails closed')
    parser.add_argument('containers', nargs='+')
    args = parser.parse_args(argv)
    try:
        report = run(args.containers, args.days, args.apply)
    except (ValueError, OverflowError, OSError, subprocess.SubprocessError) as error:
        print('BLOCKED: ' + (str(error) if isinstance(error, ValueError) else type(error).__name__), file=sys.stderr)
        return 1
    for container, count in report.items():
        print('audit %s: %d timestamped line(s) returned up to %d-day cutoff; retention not enforced' %
              (container, count, args.days))
    return 0


if __name__ == '__main__':
    sys.exit(main())
