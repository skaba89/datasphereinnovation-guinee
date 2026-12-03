"""Enforce a maximum age on Docker json-file container logs (published retention: 12 months).

Docker's json-file driver only bounds log size (max-size/max-file), not age. This tool drops
log lines older than the retention period from the active and rotated files of the named
containers. Dry run by default; --apply writes. It prints counts only, never log content.

Usage (root, on the host):
    python3 container_log_retention.py --days 365 dsig-public-vitrine-1 vps-proxy-caddy-1
    python3 container_log_retention.py --days 365 --apply dsig-public-vitrine-1 vps-proxy-caddy-1

Limit: the active file is rewritten in place (truncate, then write the kept lines); a line
the daemon appends between the read and the truncate can be lost. Run it at a quiet hour.
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

NAME = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$')
LOG_PATH = re.compile(r'^/var/lib/docker/containers/[a-f0-9]{64}/[a-f0-9]{64}-json\.log$')


def line_time(line):
    """UTC timestamp of a json-file log line, or None when it cannot be read."""
    try:
        stamp = json.loads(line)['time']
        return dt.datetime.strptime(stamp[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=dt.timezone.utc)
    except (ValueError, KeyError, TypeError):
        return None


def split(lines, cutoff):
    """Keep lines at or after cutoff. Unreadable lines are kept (never drop what cannot be dated)."""
    kept = [line for line in lines if (line_time(line) or cutoff) >= cutoff]
    return kept, len(lines) - len(kept)


def purge_file(path, cutoff, apply, active):
    with open(path, 'rb') as f:
        lines = f.read().splitlines(keepends=True)
    kept, dropped = split(lines, cutoff)
    if not apply or not dropped:
        return dropped
    if active:
        # The daemon holds the inode open in append mode: rewrite in place, never replace the file.
        with open(path, 'r+b') as f:
            current = f.read().splitlines(keepends=True)
            kept, dropped = split(current, cutoff)
            f.seek(0)
            f.truncate()
            f.write(b''.join(kept))
    elif kept:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.retention-')
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(b''.join(kept))
            os.chmod(tmp, os.stat(path).st_mode & 0o777)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    else:
        os.unlink(path)
    return dropped


def log_path(container, inspect, pattern=LOG_PATH):
    if not NAME.match(container):
        raise ValueError('invalid container name')
    path = inspect(container)
    if not pattern.match(path):
        raise ValueError('unexpected log path')
    return path


def docker_inspect(container):
    out = subprocess.run(['docker', 'inspect', '-f', '{{.LogPath}}', container],
                         check=True, capture_output=True, text=True).stdout
    return out.strip()


def run(containers, days, apply, now=None, inspect=docker_inspect, pattern=LOG_PATH):
    if not isinstance(days, int) or days < 1:
        raise ValueError('days must be a positive integer')
    now = now or dt.datetime.now(dt.timezone.utc)
    cutoff = now - dt.timedelta(days=days)
    report = {}
    for container in containers:
        path = log_path(container, inspect, pattern)
        files = [path] + sorted(glob.glob(glob.escape(path) + '.*'))
        report[container] = sum(purge_file(p, cutoff, apply, p == path) for p in files
                                if re.fullmatch(re.escape(path) + r'(\.\d+)?', p))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--days', type=int, default=365)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('containers', nargs='+')
    args = parser.parse_args(argv)
    try:
        report = run(args.containers, args.days, args.apply)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print('BLOCKED: ' + (str(error) if isinstance(error, ValueError) else type(error).__name__), file=sys.stderr)
        return 1
    mode = 'apply' if args.apply else 'dry-run'
    for container, dropped in report.items():
        print('%s %s: %d line(s) older than %d days %s' % (
            mode, container, dropped, args.days, 'removed' if args.apply else 'to remove'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
