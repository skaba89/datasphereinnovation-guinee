"""VPS-side provisioning of public REC authority material, revocations and ledgers.

Root only, public material only, create-only. Never generates or accepts a private
key, never overwrites, resets or repairs: partial state fails closed for manual review.
"""
import argparse
import fcntl
import json
import os
import re
import sqlite3
import stat
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
import rec_approval_replay
import rec_authority_revocation as revocation
import rec_operational_ledger
from rec_operational_authority_loader import FILES,load_all
from rec_registry_reader import checked_dir,read_private

LEDGERS=dict(rehearsal=rec_approval_replay,operational=rec_operational_ledger)
NAMES={name for pair in FILES.values() for name in pair}
# The executor keeps using the rehearsal ledger already in service here; a second one would forget consumed approvals.
REHEARSAL_LEDGER=Path('/etc/dsig-rec/authority')/rec_approval_replay.FILENAME
PRIVATE_SUFFIXES=('.pem','.key','.p8','.pk8','.nonces')


def utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def opened(path,owner):
    """Open a private directory whose ancestors cannot be swapped by another user."""
    path=Path(path)
    if not path.is_absolute() or path.resolve()!=path:
        raise ValueError('absolute canonical path required')
    for parent in path.parents:
        info=parent.lstat()
        sticky=owner!=0 and info.st_mode&stat.S_ISVTX
        if info.st_uid not in (0,owner) or info.st_mode&0o022 and not sticky:
            raise ValueError('unsafe ancestor directory')
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        checked_dir(fd,owner)
    except BaseException:
        os.close(fd)
        raise
    return fd


def create(fd,name,value):
    out=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
    with os.fdopen(out,'wb') as stream:
        os.fchmod(stream.fileno(),0o600)
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())
    os.fsync(fd)


def denied(error):
    raise error


def no_private_key(root):
    for folder,_,names in os.walk(root,onerror=denied):
        for name in names:
            path=Path(folder)/name
            if path.suffix.lower() in PRIVATE_SUFFIXES:
                raise ValueError('private key material present')
            if not stat.S_ISREG(path.lstat().st_mode):
                continue
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd,'rb') as stream:
                if b'PRIVATE KEY' in stream.read(4*1024*1024):
                    raise ValueError('private key material present')


def incoming(source):
    """Read exactly the six public files; any other entry is refused."""
    fd=os.open(Path(source),os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        if set(os.listdir(fd))!=NAMES:
            raise ValueError('source must contain exactly the six public files')
        result={}
        for name in sorted(NAMES):
            child=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
            with os.fdopen(child,'rb') as stream:
                info=os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_size>65:
                    raise ValueError('unsafe source file')
                result[name]=stream.read(66)
        return result
    finally:
        os.close(fd)


def install(source,destination,revocations,pins,*,owner=0):
    """Create one new authority generation; pins come from an independent channel."""
    if set(pins)!=set(FILES) or revocation.review(revocations,pins,owner)['status']!='PASS':
        raise ValueError('pins are not three distinct unrevoked pins')
    no_private_key(source)
    material=incoming(source)
    for role,(public_name,pin_name) in FILES.items():
        public=material[public_name]
        if (len(public)!=32 or sha256(public).hexdigest()!=pins[role]
                or material[pin_name]!=pins[role].encode()+b'\n'):
            raise ValueError('source does not match the trusted pins')
    destination=Path(destination)
    parent=opened(destination.parent,owner)
    try:
        if destination.resolve()!=destination:
            raise ValueError('absolute canonical path required')
        no_private_key(destination.parent)
        os.mkdir(destination.name,0o700,dir_fd=parent)
        fd=os.open(destination.name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
        try:
            os.fchmod(fd,0o700)
            checked_dir(fd,owner)
            for name in sorted(NAMES):
                create(fd,name,material[name])
        finally:
            os.close(fd)
        os.fsync(parent)
    finally:
        os.close(parent)
    return status(destination,revocations,pins,owner=owner)


def status(directory,revocations,pins,*,owner=0,expected_head=None):
    """Read-only check that the installed generation is usable by the executor."""
    fd=opened(directory,owner)
    try:
        load_all(directory,trusted_rehearsal_pin=pins['rehearsal'],trusted_business_pin=pins['business'],
                 trusted_operational_pin=pins['operational'],owner=owner)
        checked=revocation.review(revocations,pins,owner,expected_head=expected_head)
        if checked['status']!='PASS' or set(os.listdir(fd))!=NAMES:
            raise ValueError('authority generation rejected')
    finally:
        os.close(fd)
    return dict(status='PASS',scope='authority_public_material',pins=dict(pins),
                revocation_head=checked['revocation_head'],operational_permit=False,
                production_authorized=False)


def init_revocations(directory,*,owner=0):
    fd=opened(directory,owner)
    try:
        create(fd,revocation.NAME,revocation.genesis(utc()))
        records=revocation.parse(read_private(fd,revocation.NAME,owner))
        return dict(status='PASS',scope='revocation_list_created',revocation_head=records[-1]['hash'])
    finally:
        os.close(fd)


def revoke(directory,role,pin,reason,*,owner=0):
    fd=opened(directory,owner)
    try:
        out=os.open(revocation.NAME,os.O_WRONLY|os.O_APPEND|os.O_NOFOLLOW,dir_fd=fd)
        try:
            fcntl.flock(out,fcntl.LOCK_EX|fcntl.LOCK_NB)
            raw=read_private(fd,revocation.NAME,owner)
            line=revocation.entry(revocation.parse(raw),role=role,pin=pin,reason=reason,revoked_at=utc())
            if os.write(out,line)!=len(line):
                raise OSError('partial append')
            os.fsync(out)
            stored=read_private(fd,revocation.NAME,owner)
        finally:
            os.close(out)
        if stored!=raw+line:
            raise ValueError('append not verified')
        return dict(status='PASS',scope='authority_revoked',role=role,pin=pin,
                    revocation_head=revocation.parse(stored)[-1]['hash'])
    finally:
        os.close(fd)


def init_ledger(kind,directory,revocations,*,owner=0):
    """One initialization per kind for the life of the host, even if the file vanishes."""
    if owner!=os.geteuid():
        raise PermissionError('ledger owner must run this command')
    module=LEDGERS[kind]
    path=Path(directory)/module.FILENAME
    os.close(opened(directory,owner))
    if os.path.lexists(path) or kind=='rehearsal' and os.path.lexists(REHEARSAL_LEDGER):
        raise FileExistsError('ledger already exists')
    fd=opened(revocations,owner)
    try:
        revocation.parse(read_private(fd,revocation.NAME,owner))
        create(fd,'ledger-'+kind+'.initialized',utc().encode()+b'\n')
    finally:
        os.close(fd)
    module.initialize(path)
    return dict(status='PASS',scope='ledger_initialized_once',kind=kind,path=str(path))


def main(argv=None):
    parser=argparse.ArgumentParser(description='Elements publics des autorites REC (root).',allow_abbrev=False)
    commands=parser.add_subparsers(dest='command',required=True)
    def command(name,*options):
        sub=commands.add_parser(name,allow_abbrev=False)
        for option in options:
            sub.add_argument(option,required=True)
        return sub
    pins=tuple('--'+role+'-pin' for role in FILES)
    command('install','--source','--destination','--revocations',*pins)
    command('status','--directory','--revocations',*pins).add_argument('--revocation-head')
    command('init-revocations','--directory')
    sub=command('revoke','--directory','--pin')
    sub.add_argument('--role',required=True,choices=revocation.ROLES)
    sub.add_argument('--reason',required=True,choices=revocation.REASONS)
    command('init-ledger','--directory','--revocations').add_argument('--kind',required=True,choices=sorted(LEDGERS))
    args=parser.parse_args(argv)
    try:
        if os.geteuid()!=0:
            raise PermissionError('root required')
        given={role:getattr(args,role+'_pin') for role in FILES if hasattr(args,role+'_pin')}
        if any(not re.fullmatch(r'[0-9a-f]{64}',p) for p in given.values()):
            raise ValueError('invalid pin')
        if args.command=='install':
            result=install(args.source,args.destination,args.revocations,given)
        elif args.command=='status':
            result=status(args.directory,args.revocations,given,expected_head=args.revocation_head)
        elif args.command=='init-revocations':
            result=init_revocations(args.directory)
        elif args.command=='revoke':
            result=revoke(args.directory,args.role,args.pin,args.reason)
        else:
            result=init_ledger(args.kind,args.directory,args.revocations)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError,sqlite3.Error) as error:
        result=dict(status='BLOCKED',error=type(error).__name__,reason=str(error))
    print(json.dumps(result,sort_keys=True))
    return 0 if result['status']=='PASS' else 1


if __name__=='__main__':
    raise SystemExit(main())
