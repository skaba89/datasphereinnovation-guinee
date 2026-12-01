#!/usr/bin/env python3
"""Business acceptance of an exact candidate image, started here in an isolated container.

The virus scanner is a protocol emulator (clamd cannot run here): documents are exercised,
malware detection is not. No network, port, mount, volume or existing data: the real probes of
rec_business_acceptance.py run over the container loopback, inside the candidate.
Writes the report consumed by the release gate (control business_validation).
"""
import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cryptography.fernet import Fernet  # noqa: E402

from rec_business_evidence import CHECKS  # noqa: E402
from rec_isolated_docker_lifecycle import exact_result  # noqa: E402
from rec_live_preflight import DOCKER  # noqa: E402
from rec_registry_reader import decode, sha  # noqa: E402

ENV = {'PATH': '/usr/bin:/bin', 'HOME': '/root', 'DOCKER_HOST': 'unix:///var/run/docker.sock'}
ORIGIN = 'https://rec.dsig-consulting.com'
# Runs inside the candidate: the acceptance source arrives on stdin, secrets never leave the container.
DRIVER = r'''
import json, os, socket, sqlite3, struct, sys, threading, time, types
listener = socket.socket(socket.AF_UNIX)
listener.bind('/tmp/scan.sock')
listener.listen(8)
def scanner():
    while True:
        with listener.accept()[0] as peer, peer.makefile('rb') as stream:
            if stream.read(10) == b'zINSTREAM\0':
                while True:
                    size = struct.unpack('!I', stream.read(4))[0]
                    if not size:
                        break
                    stream.read(size)
                peer.sendall(b'stream: OK\0')
threading.Thread(target=scanner, daemon=True).start()
module = types.ModuleType('acceptance')
module.__file__ = '/app/scripts/rec_business_acceptance.py'
exec(compile(sys.stdin.read(), module.__file__, 'exec'), module.__dict__)
db = sqlite3.connect('file:/app/data/requests.sqlite3?mode=ro', uri=True)
empty = all(db.execute('SELECT count(*) FROM ' + t).fetchone() == (0,)
            for t in ('requests', 'organizations', 'opportunities', 'invoices', 'payments', 'documents', 'credentials'))
db.close()
client = module.Client('http://127.0.0.1:8080')
scenario = module.provision(client, os.environ['DSIG_ADMIN_TOKEN'])
time.sleep(65)  # the login rate limit and the one-use TOTP step consumed by provisioning must expire
report, probes = module.candidate(client, scenario, sys.argv[1], write=True)
print(json.dumps(dict(empty=empty, report=report, probes=probes)))
'''


def docker(*args, timeout=60, **kw):
    return subprocess.run([DOCKER, *args], check=True, capture_output=True, timeout=timeout, env=ENV, **kw).stdout


def inspect(cid):
    row, = json.loads(docker('container', 'inspect', cid))
    return row


def isolated(row, image):
    host = row['HostConfig']
    return (row['Image'] == image and host['NetworkMode'] == 'none' and row['Mounts'] == []
            and not host['PortBindings'] and host['ReadonlyRootfs'] is True and host['Privileged'] is False
            and host['CapDrop'] == ['ALL'] and set(row['NetworkSettings']['Networks']) == {'none'})


def qualify(commit, image, source, qualification):
    result = dict(scope='rec_business_acceptance_isolated', status='BLOCKED', isolated=False, synthetic_data=False,
                  qualification_report_sha256=sha(qualification), checks=dict.fromkeys(sorted(CHECKS), False),
                  production_authorized=False)
    decode(qualification)
    row, = json.loads(docker('image', 'inspect', image))
    if row['Id'] != image or (row['Config'].get('Labels') or {}).get('org.opencontainers.image.revision') != commit:
        raise ValueError('image')
    key = lambda: Fernet.generate_key().decode()
    env = dict(ENV, DSIG_ADMIN_TOKEN=secrets.token_urlsafe(32), DSIG_MFA_KEY=key(), DSIG_DOCUMENT_KEY=key(),
               DSIG_BACKUP_KEY=key())
    args = [DOCKER, 'container', 'create', '--pull=never', '--network=none', '--read-only', '--user=10001:10001',
            '--cap-drop=ALL', '--security-opt=no-new-privileges', '--memory=512m', '--pids-limit=128',
            '--no-healthcheck', '--log-driver=none',
            '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=64m',
            '--tmpfs', '/app/data:rw,nosuid,nodev,noexec,size=128m,uid=10001,gid=10001,mode=0700',
            '--env', 'DSIG_ENV=REC', '--env', 'DSIG_CLAMD_SOCKET=/tmp/scan.sock', '--env', 'DSIG_HTTPS_ORIGIN=' + ORIGIN]
    for name in ('DSIG_ADMIN_TOKEN', 'DSIG_MFA_KEY', 'DSIG_DOCUMENT_KEY', 'DSIG_BACKUP_KEY'):
        args += ['--env', name]
    cid = subprocess.run([*args, image], check=True, capture_output=True, timeout=60, env=env).stdout.decode().strip()
    if not re.fullmatch('[0-9a-f]{64}', cid):
        raise ValueError('container')
    try:
        docker('container', 'start', cid)
        before = inspect(cid)
        ready = "import urllib.request as u;u.urlopen('http://127.0.0.1:8080/api/ready',timeout=3).read()"
        for attempt in range(60):
            try:
                docker('exec', cid, 'python', '-I', '-c', ready)
                break
            except subprocess.CalledProcessError:
                if attempt == 59:
                    raise
                time.sleep(1)
        done = json.loads(docker('exec', '-i', cid, 'python', '-B', '-c', DRIVER, commit, input=source, timeout=900))
        after = inspect(cid)
        report = done['report']
        result.update(isolated=isolated(before, image) and isolated(after, image)
                      and before['State']['StartedAt'] == after['State']['StartedAt'],
                      synthetic_data=done['empty'] is True, checks=report['checks'])
        if (report['status'] == 'PASS' and report['release_id'] == commit and result['isolated']
                and result['synthetic_data'] and exact_result(report['checks'], dict.fromkeys(CHECKS, True))):
            result['status'] = 'PASS'
        return result, done['probes']
    finally:
        docker('container', 'rm', '--force', cid)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('commit')
    parser.add_argument('image', help='sha256:... image ID, available locally')
    parser.add_argument('--qualification-report', required=True, type=Path, help='report.json of the CI qualification')
    parser.add_argument('--output', required=True, type=Path, help='new file')
    args = parser.parse_args(argv)
    if not re.fullmatch('[0-9a-f]{40}', args.commit) or not re.fullmatch('sha256:[0-9a-f]{64}', args.image):
        parser.error('exact commit and image required')
    try:
        source = (ROOT / 'scripts' / 'rec_business_acceptance.py').read_bytes()
        result, probes = qualify(args.commit, args.image, source, args.qualification_report.read_bytes())
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            json.dump(result, stream, sort_keys=True, indent=2)
        print(json.dumps(dict(result, probes=probes, antivirus='emulated'), sort_keys=True, indent=2))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        result = dict(status='BLOCKED', reason=type(error).__name__, production_authorized=False)
        print(json.dumps(result))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
