"""Dynamic REC monitoring from the active registry; read-only, no remediation.

This is an additive monitor, not a replacement for the deployed 25-check monitor.
"""
import contextlib
import json
import os
import stat
import subprocess
from pathlib import Path

from rec_registry_cli import exclusive_lock, REGISTRY, LOCK
from rec_registry_reader import Registry, checked_dir, read_private
from rec_live_preflight import preflight, command, CANONICAL
from rec_transaction_journal import Journal, validate, TERMINAL

PREPARATION = frozenset(('PREPARED','BACKUP_VERIFIED'))
FLAGS = dict(automatic_remediation=False, activation_executed=False,
             startup_authorized=False, production_authorized=False)


def flock_held(info, table='/proc/locks'):
    wanted='%02x:%02x:%d' % (os.major(info.st_dev),os.minor(info.st_dev),info.st_ino)
    for line in Path(table).read_text().splitlines():
        fields=line.split()
        if len(fields)>5 and fields[1]=='FLOCK' and fields[5]==wanted:
            return True
    return False


@contextlib.contextmanager
def observed_lock(path, owner=0):
    """Detect a deployment before and after, without ever taking its lock."""
    def check():
        fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            checked_dir(fd,owner)
            info=os.stat(path.name,dir_fd=fd,follow_symlinks=False)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=owner
                    or stat.S_IMODE(info.st_mode)!=0o600 or info.st_nlink!=1):
                raise ValueError('unsafe lock')
            if flock_held(info):
                raise BlockingIOError('deployment lock held')
        finally:
            os.close(fd)
    check()
    try:
        yield
    finally:
        check()


def sample(*, registry=REGISTRY, lock=LOCK, canonical_path=Path(CANONICAL),
           journal_path=None, owner=0, invoke=command, guard=None, preparation=False):
    # preparation: the release gate is evaluated once a transaction is prepared and backed up, states in
    # which nothing has been changed yet. Alerting never sets it.
    checks = {'registry':False,'canonical_file':False,'runtime':False,
              'registry_stable':False,'journal':False}
    result = dict(status='FAIL',scope='dynamic_rec_monitor',checks=checks,
                  runtime_checks={},active_release=None,journal_state=None,**FLAGS)
    try:
        with (guard or exclusive_lock)(lock,owner), Registry(registry,owner=owner) as store:
            store.inventory()
            pointer,snapshot=store.active()
            revision=pointer['active_release']
            manifest,raw=store.release(revision)
            result['active_release']=revision
            checks['registry']=True
            fd=os.open(canonical_path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                checked_dir(fd,owner)
                canonical_raw=read_private(fd,canonical_path.name,owner)
            finally:
                os.close(fd)
            checks['canonical_file']=canonical_raw==raw
            report=preflight(manifest,raw,canonical_raw,invoke=invoke)
            result['runtime_checks']=report['checks']
            checks['runtime']=report['status']=='PASS'
            checks['registry_stable']=(store.active()[1]==snapshot and store.release(revision)==(manifest,raw))
            if journal_path is None:
                result['journal_state']='NOT_CONFIGURED'
            else:
                with Journal(journal_path,owner) as log:
                    try:
                        record=log.read()
                    except FileNotFoundError:
                        result['journal_state']='NONE'
                        checks['journal']=True
                    else:
                        state=validate(record)
                        result['journal_state']=state
                        checks['journal']=((state in TERMINAL or (preparation and state in PREPARATION)) and
                            record['target' if state=='COMMITTED' else 'source']==revision)
            result['status']='PASS' if all(checks.values()) else 'FAIL'
    except BlockingIOError:
        result['status']='DEFERRED'
        result['reason']='deployment_lock_busy'
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        result['reason']='observation_failed'
    return result


def main():
    if os.geteuid()!=0:
        report=dict(status='FAIL',reason='root_required',**FLAGS)
    else:
        report=sample(journal_path=Path('/etc/dsig-rec/transactions'),guard=observed_lock)
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status']=='PASS' else 75 if report['status']=='DEFERRED' else 1


if __name__=='__main__':
    raise SystemExit(main())
