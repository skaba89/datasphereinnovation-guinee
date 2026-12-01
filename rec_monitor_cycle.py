"""Explicit single-cycle REC monitoring and alert delivery.

No scheduling, installation, automatic remediation or production operation.
Dry run never sends or updates the alert ledger.
"""
import argparse
import json
import os
import secrets
import time
from contextlib import closing
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

from rec_dynamic_monitor import observed_lock, sample
from rec_dynamic_alert_delivery import deliver
from rec_telegram_transport import send
from rec_registry_reader import checked_dir, read_private, decode
import rec_supervision_checks as supervision

FLAGS=dict(automatic_remediation=False,activation_executed=False,
           startup_authorized=False,production_authorized=False)
STATE=Path('/var/lib/dsig-rec-dynamic-alerts')
CREDENTIALS=Path('/etc/dsig-rec/dynamic-telegram.json')
SUPERVISION=Path('/var/lib/dsig-rec-supervision')
HEARTBEAT='heartbeat.json'
MAX_DELIVERIES=5


def credentials(path,owner):
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        checked_dir(fd,owner)
        data=decode(read_private(fd,path.name,owner))
        if not isinstance(data,dict) or set(data)!={'token','chat_id'}:
            raise ValueError('invalid credential schema')
        if not all(isinstance(v,str) and v for v in data.values()):
            raise ValueError('invalid credentials')
        return data
    finally:
        os.close(fd)


def cycle(*, notify=False, state=STATE, credential_path=CREDENTIALS, owner=0,
          observe=partial(sample,guard=observed_lock), transport=send):
    result=dict(status='FAIL',monitor_status='FAIL',notification_status='NOT_ATTEMPTED',
                action='NONE',delivery_confirmed=False,state_committed=False,**FLAGS)
    try:
        report=observe(journal_path=Path('/etc/dsig-rec/transactions'),owner=owner)
        status=report.get('status')
        if status not in ('PASS','FAIL','DEFERRED'):
            status='FAIL'
        result['monitor_status']=status
        if not notify:
            result.update(status=status,notification_status='DRY_RUN')
            return result
        secret=credentials(credential_path,owner)
        delivery=deliver(state,report,now=int(time.time()),owner=owner,
                         send=lambda message:transport(secret['token'],secret['chat_id'],message))
        result.update(notification_status=delivery['status'],action=delivery['action'],
                      delivery_confirmed=delivery['delivery_confirmed'],
                      state_committed=delivery['state_committed'])
        # A successful notification does not make an unhealthy monitor healthy.
        result['status']='FAIL' if 'FAIL' in (status,delivery['status']) else (
            'DEFERRED' if 'DEFERRED' in (status,delivery['status']) else 'PASS')
    except Exception:
        # Never print credentials, raw observations, or transport exceptions.
        pass
    return result


def read_heartbeat(directory,owner):
    """Last completed cycle, None before the first one, False when unreadable."""
    try:
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    except OSError:
        return False,None
    try:
        checked_dir(fd,owner)
        if HEARTBEAT not in os.listdir(fd):
            return None,None
        data=decode(read_private(fd,HEARTBEAT,owner))
        if (set(data)!={'observed','deferred_since'} or type(data['observed']) is not int
                or type(data['deferred_since']) not in (int,type(None))):
            raise ValueError('invalid heartbeat')
        return data['observed'],data['deferred_since']
    except (OSError,ValueError,TypeError):
        return False,None
    finally:
        os.close(fd)


def write_heartbeat(directory,observed,since):
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    name='.heartbeat-'+secrets.token_hex(8)
    try:
        out=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        try:
            with os.fdopen(out,'w') as stream:
                json.dump(dict(observed=observed,deferred_since=since),stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name,HEARTBEAT,src_dir_fd=fd,dst_dir_fd=fd)
            os.fsync(fd)
        except BaseException:
            try:
                os.unlink(name,dir_fd=fd)
            except FileNotFoundError:
                pass
            raise
    finally:
        os.close(fd)


def telegram(credential_path,owner,transport):
    def deliver_event(event):
        _,kind,failed,observed=event
        stamp=datetime.fromtimestamp(observed,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        message='DSIG REC: '+kind+' '+stamp+' - '+(', '.join(json.loads(failed)) or 'supervision rétablie')
        secret=credentials(credential_path,owner)
        if transport(secret['token'],secret['chat_id'],message[:4096]) is not True:
            raise ValueError('not accepted')
    return deliver_event


def supervise(*,notify=False,state=SUPERVISION,credential_path=CREDENTIALS,owner=0,observe=None,
              transport=send,clock=time.time,probes=None,journal_root=None):
    """One integrated cycle. Without notify: no state, heartbeat or notification."""
    result=dict(status='FAIL',scope='rec_supervision',checks={},failed=[],event='NONE',
                delivery='NOT_ATTEMPTED',cycle_completed=False,**FLAGS)
    try:
        from rec_alert_outbox import deliver_one, observe_failed, open_db
        from rec_operations_health import check_outbox
        now=int(clock())
        result['observed_utc']=datetime.fromtimestamp(now,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        beat,since=read_heartbeat(state,owner) if notify else (None,None)
        if observe is None:
            from rec_operational_orchestrator import Paths
            observe=partial(sample,journal_path=Paths().journal,owner=owner,guard=observed_lock)
        checks,since=supervision.collect(observe=observe,previous_heartbeat=beat,deferred_since=since,now=now,
                                         probes=probes,journal_root=journal_root,owner=owner)
        result['checks']=checks
        result['failed']=supervision.failures(checks)
        completed=True
        if not notify:
            result['delivery']='DRY_RUN'
        else:
            def evaluate(previous):
                result['failed']=supervision.failures(checks,previous)
                return result['failed']
            with closing(open_db(Path(state))) as db:
                result['event']=observe_failed(db,evaluate,now,supervision.KNOWN)
                transmit=telegram(credential_path,owner,transport)
                for _ in range(MAX_DELIVERIES):
                    result['delivery']={'SMTP_ACCEPTED':'ACCEPTED'}.get(
                        outcome:=deliver_one(db,int(clock()),transmit),outcome)
                    if outcome!='SMTP_ACCEPTED':
                        break
            health,_=check_outbox(Path(state),datetime.fromtimestamp(int(clock()),timezone.utc),supervision.KNOWN)
            result['outbox']=health
            # monitor_checks mirrors the incident itself; the others are failures of the alert path.
            completed=all(v!='FAIL' for k,v in health.items() if k!='monitor_checks')
            write_heartbeat(state,now,since)
        result['cycle_completed']=completed
        if completed and not result['failed']:
            result['status']='DEFERRED' if 'IN_DEPLOYMENT' in checks.values() else 'PASS'
    except Exception as error:
        # Type only: messages could carry credentials or raw observations.
        result['error']=type(error).__name__
    return result


def gate_report(*,state=SUPERVISION,owner=0,observe=None,clock=time.time,backups=None,proofs=None):
    """Read-only supervision report consumed by the release gate. Nothing is sent or written."""
    from rec_dynamic_monitor import PREPARATION
    from rec_operations_health import inspect
    if observe is None:
        from rec_operational_orchestrator import Paths
        observe=partial(sample,journal_path=Paths().journal,owner=owner,guard=observed_lock,preparation=True)
    monitor=observe()
    # The transaction being prepared is the only incident the gate may see open.
    preparing=monitor.get('status')=='PASS' and monitor.get('journal_state') in PREPARATION
    health=inspect(Path(state),Path(backups or supervision.BACKUPS),Path(proofs or supervision.PROOFS),
                   datetime.fromtimestamp(int(clock()),timezone.utc),supervision.KNOWN,
                   frozenset(('transaction:warn',)) if preparing else frozenset())
    return dict(monitor=monitor,health=health)


def deadman(*,state=SUPERVISION,owner=0,clock=time.time):
    """Independent liveness check of the supervision; its unit alerts through OnFailure."""
    beat,_=read_heartbeat(state,owner)
    valid=type(beat) is int and -60<=clock()-beat<=supervision.MAX_HEARTBEAT
    reason='heartbeat_unreadable' if beat is False else 'heartbeat_missing' if beat is None else 'heartbeat_stale'
    return dict(status='PASS' if valid else 'FAIL',scope='rec_supervision_deadman',
                reason=None if valid else reason,**FLAGS)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--notify',action='store_true',help='explicitly enable Telegram delivery')
    parser.add_argument('--supervise',action='store_true',help='integrated supervision cycle')
    parser.add_argument('--deadman',action='store_true',help='check the supervision heartbeat only')
    parser.add_argument('--gate-report',action='store_true',help='print the release gate supervision report')
    args=parser.parse_args(argv)
    if args.gate_report and (args.notify or args.supervise or args.deadman):
        parser.error('--gate-report is exclusive')
    if args.deadman and (args.notify or args.supervise):
        parser.error('--deadman is exclusive')
    if os.geteuid()!=0:
        result=dict(status='FAIL',reason='root_required',**FLAGS)
    elif args.gate_report:
        result=gate_report()
        print(json.dumps(result,sort_keys=True))
        return 0 if result['monitor']['status']==result['health']['status']=='PASS' else 1
    elif args.deadman:
        result=deadman()
    elif args.supervise:
        result=supervise(notify=args.notify)
        if args.notify:
            # Incidents leave through the outbox; a failed unit means the supervision itself is broken.
            print(json.dumps(result,sort_keys=True))
            return 0 if result['cycle_completed'] else 1
    else:
        result=cycle(notify=args.notify)
    print(json.dumps(result,sort_keys=True))
    return 0 if result['status']=='PASS' else 75 if result['status']=='DEFERRED' else 1


if __name__=='__main__':
    raise SystemExit(main())
