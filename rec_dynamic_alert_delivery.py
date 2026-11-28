"""Durable REC alert delivery state. Transport supplied by caller.

At-least-once delivery: a crash after remote acceptance but before local
commit can duplicate a notification. No real transport or remediation here.
"""
import os
import secrets
import stat
from pathlib import Path

from rec_registry_cli import exclusive_lock
from rec_registry_reader import checked_dir, read_private, decode
from rec_transaction_journal import canonical
from rec_dynamic_alert_policy import evaluate, initial, FLAGS

NAME='dynamic-alert-state.json'
LOCK='dynamic-alert.lock'


def write_state(fd,state,*,create=False):
    temp='.alert-'+secrets.token_hex(16)
    out=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
    try:
        with os.fdopen(out,'wb') as stream:
            stream.write(canonical(state))
            stream.flush()
            os.fsync(stream.fileno())
        if create:
            os.link(temp,NAME,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
            os.unlink(temp,dir_fd=fd)
        else:
            os.replace(temp,NAME,src_dir_fd=fd,dst_dir_fd=fd)
        os.fsync(fd)
    finally:
        try:
            os.unlink(temp,dir_fd=fd)
        except FileNotFoundError:
            pass


def initialize(directory,*,owner=0):
    directory=Path(directory)
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        checked_dir(fd,owner)
        if os.listdir(fd):
            raise FileExistsError('alert directory not empty')
        lock=os.open(LOCK,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        os.close(lock)
        write_state(fd,initial(),create=True)
    finally:
        os.close(fd)


def deliver(directory,report,*,now,send,owner=0):
    result=dict(status='FAIL',action='NONE',delivery_confirmed=False,state_committed=False,**FLAGS)
    directory=Path(directory)
    try:
        with exclusive_lock(directory/LOCK,owner):
            fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                checked_dir(fd,owner)
                state=decode(read_private(fd,NAME,owner))
                decision=evaluate(report,state,now=now)
                result['action']=decision['action']
                if decision['action']!='NONE':
                    # Only literal True means the transport accepted the notification.
                    if send(decision['message']) is not True:
                        return result
                    result['delivery_confirmed']=True
                if decision['next_state']!=state:
                    write_state(fd,decision['next_state'])
                result.update(status='PASS',state_committed=True)
            finally:
                os.close(fd)
    except BlockingIOError:
        result['status']='DEFERRED'
    except Exception:
        # Do not expose transport exceptions, URLs, tokens or report contents.
        pass
    return result
