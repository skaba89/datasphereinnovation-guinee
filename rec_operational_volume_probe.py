"""Measure the REC database without writing to the data volume.

live() reads through the pinned running container. compatibility() copies the
quiesced database into a tmpfs of a disposable container of the rollback image
and starts the application there; the volume is mounted read-only.
"""
import json
import re
import secrets
import subprocess

from rec_live_preflight import DOCKER, command, inspect
from rec_protected_docker_resources import REC_VOLUME
from rec_protected_service_inventory import CID
from rec_transaction_journal import digest

# Only rows the application itself expires may legitimately disappear.
EXPIRING = frozenset(('sessions', 'access_events', 'consumed', 'contact_mail', 'contact_mail_recipient'))

MEASURE = r'''
import json, sqlite3
def measure(uri):
    db = sqlite3.connect(uri, uri=True, timeout=10)
    try:
        db.execute('BEGIN')
        tables = {}
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            q = '"' + name.replace('"', '""') + '"'
            tables[name] = dict(rows=db.execute('SELECT count(*) FROM ' + q).fetchone()[0],
                                columns=sorted(r[1] for r in db.execute('PRAGMA table_info(' + q + ')')))
        return dict(integrity=db.execute('PRAGMA integrity_check').fetchall() == [('ok',)],
                    foreign_keys=db.execute('PRAGMA foreign_key_check').fetchall() == [], tables=tables)
    finally:
        db.close()
'''
LIVE = MEASURE + "\nprint(json.dumps(measure('file:/app/data/requests.sqlite3?mode=ro')))\n"
COMPATIBILITY = MEASURE + r'''
import os, shutil, sys, threading, urllib.request, http.server
for suffix in ('', '-wal', '-journal'):
    path = '/volume/requests.sqlite3' + suffix
    if os.path.exists(path):
        shutil.copyfile(path, '/app/data/requests.sqlite3' + suffix)
before = measure('file:/app/data/requests.sqlite3')
sys.path.insert(0, '/app')
os.chdir('/app')
import server
with server.connect():
    pass
httpd = getattr(server, 'BoundedHTTPServer', http.server.ThreadingHTTPServer)(('127.0.0.1', 0), server.Handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
def get(path):
    with urllib.request.urlopen('http://127.0.0.1:%d%s' % (httpd.server_address[1], path), timeout=5) as r:
        return json.loads(r.read(4096))
health, ready = get('/api/health'), get('/api/ready')
after = measure('file:/app/data/requests.sqlite3')
os.write(1, (json.dumps(dict(before=before, after=after, health=health.get('status') == 'ok',
                             ready=ready.get('status') == 'ready')) + '\n').encode())
os._exit(0)
'''


def valid(report):
    return (type(report) is dict and set(report) == {'integrity', 'foreign_keys', 'tables'}
            and report['integrity'] is True and report['foreign_keys'] is True
            and type(report['tables']) is dict and bool(report['tables'])
            and all(type(t) is dict and set(t) == {'rows', 'columns'} and type(t['rows']) is int
                    and type(t['columns']) is list and t['columns'] for t in report['tables'].values()))


def compare(before, after):
    """No table, column or durable row may disappear; additive changes are allowed."""
    if not valid(before) or not valid(after):
        return False
    for name, old in before['tables'].items():
        new = after['tables'].get(name)
        if new is None or not set(old['columns']) <= set(new['columns']):
            return False
        if new['rows'] < old['rows'] and name not in EXPIRING:
            return False
    return True


def live(container_id, *, invoke=command):
    if not re.fullmatch(CID, container_id):
        raise ValueError('container identity')
    report = json.loads(invoke([DOCKER, 'exec', container_id, 'python', '-I', '-B', '-c', LIVE]))
    if not valid(report):
        raise ValueError('live database integrity')
    return report


def users(invoke=command):
    """Every container, in any state, attached to the REC volume."""
    ids = invoke([DOCKER, 'container', 'ls', '--all', '--quiet', '--no-trunc',
                  '--filter', 'volume=' + REC_VOLUME]).decode().split()
    if any(not re.fullmatch(CID, i) for i in ids):
        raise ValueError('volume users')
    return sorted(ids)


def quiesced(container_id, *, invoke=command):
    """The failed target is stopped and nothing else can write the volume."""
    if users(invoke) != [container_id]:
        return False
    state = inspect(container_id, invoke)['State']
    return state['Running'] is False and state['Restarting'] is False and state['Status'] == 'exited'


def compatibility(image_id, *, invoke=command):
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', image_id):
        raise ValueError('image identity')
    nonce = secrets.token_hex(32)
    cid = None
    try:
        cid = invoke([DOCKER, 'container', 'create', '--pull=never', '--network=none', '--read-only',
                      '--user=10001:10001', '--cap-drop=ALL', '--security-opt=no-new-privileges',
                      '--memory=512m', '--memory-swap=512m', '--cpus=1', '--pids-limit=128', '--no-healthcheck',
                      '--label', 'com.dsig.invocation=' + nonce,
                      '--mount', 'type=volume,src=' + REC_VOLUME + ',dst=/volume,readonly,volume-nocopy',
                      '--tmpfs', '/app/data:rw,nosuid,nodev,noexec,size=256m,uid=10001,gid=10001,mode=0700',
                      '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=64m',
                      '--env', 'DSIG_ENV=REC', '--env', 'DSIG_DB=/app/data/requests.sqlite3',
                      '--env', 'DSIG_CONTAINER=0', '--env', 'DSIG_HTTPS_ORIGIN=',
                      '--entrypoint=/usr/local/bin/python', image_id, '-I', '-B', '-c', COMPATIBILITY]).decode().strip()
        if not re.fullmatch(CID, cid):
            cid = None
            raise ValueError('helper identity')
        obj = inspect(cid, invoke)
        if obj['Config']['Labels'].get('com.dsig.invocation') != nonce or obj['Image'] != image_id:
            cid = None
            raise ValueError('helper ownership')
        report = json.loads(invoke([DOCKER, 'container', 'start', '--attach', cid]))
        ok = (set(report) == {'before', 'after', 'health', 'ready'} and report['health'] is True
              and report['ready'] is True and compare(report['before'], report['after'])
              and inspect(cid, invoke)['State']['ExitCode'] == 0)
        return dict(status='PASS' if ok else 'BLOCKED', scope='rollback_image_data_compatibility',
                    image_id=image_id, data=report['before'], evidence_sha256=digest(report),
                    volume_mutated=False)
    except subprocess.CalledProcessError:
        return dict(status='BLOCKED', scope='rollback_image_data_compatibility', image_id=image_id,
                    volume_mutated=False)
    finally:
        if cid is not None:
            invoke([DOCKER, 'container', 'rm', '--force', cid])
