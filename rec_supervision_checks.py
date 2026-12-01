"""Read-only REC supervision probes. Every probe returns PASS, WARN, FAIL or UNKNOWN.

Only PASS is healthy: anything that cannot be evaluated is UNKNOWN and alerts.
No remediation, no deployment lock acquisition, no secret in any result.
"""
import contextlib
import http.client
import importlib.util
import json
import os
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from rec_dynamic_alert_policy import DEFER_SECONDS, RUNTIME, TOP
from rec_monitor_readiness_summary import summarize
from rec_registry_reader import decode, read_private, checked_dir
from rec_transaction_journal import TERMINAL

SCRIPTS = Path(__file__).resolve().parent/'scripts'
if SCRIPTS.is_dir() and str(SCRIPTS) not in sys.path:
    sys.path.insert(0,str(SCRIPTS))

HEALTH = ('127.0.0.1',8300)
TLS_HOST = 'rec.dsig-consulting.com'
BACKUPS = Path('/home/ubuntu/dsig-backups')
PROOFS = Path('/home/ubuntu/dsig-b2-automation')
FILESYSTEMS = ('/','/var/lib/docker','/home/ubuntu')
SPACE = (0.15,0.08)
MEMORY = (0.15,0.07)
LOAD = (1.5,3.0)
TLS_DAYS = (21,7)
MAX_HEARTBEAT = 600
TIMERS = ('dsig-rec-backup','dsig-rec-b2','dsig-rec-backup-audit')
CRITICAL = {'ACTIVATING','VERIFYING','ROLLBACK_REQUIRED','MANUAL_REQUIRED'}
LEVELS = ('WARN','FAIL','UNKNOWN')
# `journal` is superseded by the transaction probe, `runtime` by its detailed checks.
DRIFT = tuple(sorted((TOP-{'journal','runtime'})|{'runtime.'+n for n in RUNTIME}))
HOST = ('service_health','service_readiness','cpu_load','memory','disk_space','disk_inodes',
        'backup_local','backup_remote_receipt','backup_units','backup_residue',
        'tls_certificate','transaction','deployment_lock','observation','supervision_gap')
NAMES = frozenset(HOST)|{'drift.'+n for n in DRIFT}
KNOWN = frozenset(n+':'+level.lower() for n in NAMES for level in LEVELS)
# Legitimately disturbed while a deployment holds the global lock.
DEPLOYMENT_SCOPED = {'service_health','service_readiness','observation'}|{'drift.'+n for n in DRIFT}


@contextlib.contextmanager
def deadline(seconds):
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    def expire(*_):
        raise TimeoutError('probe deadline')
    previous=signal.signal(signal.SIGALRM,expire)
    signal.setitimer(signal.ITIMER_REAL,seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,previous)


def probe(function,seconds=20):
    try:
        with deadline(seconds):
            value=function()
        return value if value in ('PASS',)+LEVELS else 'UNKNOWN'
    except Exception:
        return 'UNKNOWN'


def level_low(value,thresholds):
    return 'FAIL' if value<thresholds[1] else 'WARN' if value<thresholds[0] else 'PASS'


def http_status(path,expected,address=HEALTH):
    connection=http.client.HTTPConnection(*address,timeout=5)
    try:
        connection.request('GET','/api/'+path)
        response=connection.getresponse()
        body=json.loads(response.read(4096))
        return 'PASS' if response.status==200 and body['status']==expected else 'FAIL'
    except (OSError,http.client.HTTPException,ValueError,KeyError,TypeError):
        return 'FAIL'
    finally:
        connection.close()


def disk_space(paths=FILESYSTEMS,statvfs=os.statvfs):
    return level_low(min(i.f_bavail/i.f_blocks for i in map(statvfs,paths)),SPACE)


def disk_inodes(paths=FILESYSTEMS,statvfs=os.statvfs):
    # f_files is 0 on filesystems without a fixed inode table: nothing to exhaust.
    return level_low(min(i.f_favail/i.f_files if i.f_files else 1 for i in map(statvfs,paths)),SPACE)


def memory(path='/proc/meminfo'):
    values={k:int(v.split()[0]) for k,v in (line.split(':',1) for line in Path(path).read_text().splitlines())}
    return level_low(values['MemAvailable']/values['MemTotal'],MEMORY)


def cpu_load(path='/proc/loadavg',cpus=os.cpu_count):
    ratio=float(Path(path).read_text().split()[1])/cpus()
    return 'FAIL' if ratio>=LOAD[1] else 'WARN' if ratio>=LOAD[0] else 'PASS'


def tls_certificate(host=TLS_HOST,*,address=None,port=443,context=None,now=time.time):
    context=context or ssl.create_default_context()
    try:
        with socket.create_connection((address or host,port),timeout=8) as raw:
            with context.wrap_socket(raw,server_hostname=host) as tls:
                expires=ssl.cert_time_to_seconds(tls.getpeercert()['notAfter'])
    except ssl.SSLCertVerificationError:
        return 'FAIL'
    return level_low((expires-now())/86400,TLS_DAYS)


def backup_local(directory=BACKUPS,now=time.time):
    spec=importlib.util.spec_from_file_location('dsig_monitor',SCRIPTS/'monitor-rec.py')
    legacy=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    return 'PASS' if legacy.backup_recent(Path(directory),now()) else 'FAIL'


def backup_remote(backups=BACKUPS,proofs=PROOFS,now=None):
    from rec_operations_health import check_b2
    return check_b2(Path(backups),Path(proofs),now or datetime.now(timezone.utc))[0]


def backup_residue(directory=BACKUPS,now=time.time):
    from rec_temp_residue_audit import audit
    owner=os.lstat(directory).st_uid
    return {'PASS':'PASS','REVIEW_REQUIRED':'WARN'}.get(
        audit(directory,owner=owner,now=int(now()))['status'],'UNKNOWN')


def show(unit,key):
    return subprocess.run(['/usr/bin/systemctl','show','--property='+key,'--value',unit],check=True,
                          capture_output=True,text=True,timeout=5).stdout.strip()


def backup_units(show=show):
    for name in TIMERS:
        if show(name+'.timer','ActiveState')!='active' or show(name+'.service','Result')!='success':
            return 'FAIL'
    return 'PASS'


def read_state(directory,name,validate,owner):
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        checked_dir(fd,owner)
        names=set(os.listdir(fd))
        return names,validate(decode(read_private(fd,name,owner))) if name in names else None
    finally:
        os.close(fd)


def transaction(paths=None,*,owner=0,in_deployment=False):
    """Journals are replaced atomically, so reading them needs no deployment lock."""
    from rec_operational_orchestrator import ATTEMPT, ROLLBACK_ATTEMPT, Paths
    from rec_operational_journal_contract import validate as operational_state
    from rec_operational_journal_storage import NAME as CONTRACT
    from rec_transaction_journal import NAME as REHEARSAL, validate as rehearsal_state
    paths=paths or Paths()
    names,state=read_state(paths.operational,CONTRACT,operational_state,owner)
    _,rehearsal=read_state(paths.journal,REHEARSAL,rehearsal_state,owner)
    states={state,rehearsal}-{None}
    attempts=names&{ATTEMPT,ROLLBACK_ATTEMPT}
    if 'MANUAL_REQUIRED' in states:
        return 'FAIL'
    if in_deployment:
        return 'PASS'
    if states&CRITICAL or (attempts and state not in TERMINAL):
        return 'FAIL'
    # A pending or closed transaction stays visible until the operator archives it.
    return 'WARN' if states else 'PASS'


def collect(*,observe,previous_heartbeat,deferred_since,now,probes=None,journal_root=None,owner=0):
    """Run every probe. Returns (checks, deferred_since)."""
    try:
        with deadline(150):
            report=observe()
        status=report['status']
    except Exception:
        report,status={},'UNKNOWN'
    busy=status=='DEFERRED' and report.get('reason')=='deployment_lock_busy'
    since=(deferred_since if deferred_since is not None else now) if busy else None
    masked=busy and 0<=now-since<DEFER_SECONDS
    active=dict(service_health=lambda:http_status('health','ok'),
        service_readiness=lambda:http_status('ready','ready'),cpu_load=cpu_load,memory=memory,
        disk_space=disk_space,disk_inodes=disk_inodes,backup_local=backup_local,
        backup_remote_receipt=backup_remote,backup_units=backup_units,backup_residue=backup_residue,
        tls_certificate=tls_certificate,
        transaction=lambda:transaction(journal_root,owner=owner,in_deployment=masked))
    active.update(probes or {})
    checks={name:probe(function,60 if name=='backup_remote_receipt' else 20)
            for name,function in active.items()}
    checks['deployment_lock']='FAIL' if busy and not masked else 'PASS'
    checks['supervision_gap']=('UNKNOWN' if previous_heartbeat is False else 'PASS' if previous_heartbeat is None
                               or 0<=now-previous_heartbeat<=MAX_HEARTBEAT else 'WARN')
    evaluated=(status in ('PASS','FAIL') and report.get('reason') is None
               and isinstance(report.get('checks'),dict) and isinstance(report.get('runtime_checks'),dict))
    checks['observation']='PASS' if evaluated else 'UNKNOWN'
    failed=summarize(report)['failed_checks'] if evaluated else []
    for name in DRIFT:
        checks['drift.'+name]='UNKNOWN' if not evaluated else 'FAIL' if name in failed else 'PASS'
    if masked:
        checks.update(dict.fromkeys(DEPLOYMENT_SCOPED,'IN_DEPLOYMENT'))
    return checks,since


def failures(checks,previous=()):
    """Alert identifiers. A check masked by a deployment keeps its last known state."""
    if set(checks)!=NAMES:
        raise ValueError('incomplete supervision report')
    result=set()
    for name,value in checks.items():
        if value=='IN_DEPLOYMENT' and name in DEPLOYMENT_SCOPED:
            result|={old for old in previous if old.rpartition(':')[0]==name}
        elif value!='PASS':
            result.add(name+':'+(value if value in LEVELS else 'UNKNOWN').lower())
    # One identifier is enough when nothing at all could be observed.
    if 'observation:unknown' in result:
        result={n for n in result if not n.startswith('drift.')}
    return sorted(result)
