"""Append-only REC authority revocation list, reviewed fail-closed.

A missing, empty, torn or altered list blocks every pin. Removal of trailing
records by a privileged host operator is detected only with expected_head, kept
off the host by the operator.
"""
import os
import re
from pathlib import Path
from prod_authorization import timestamp
from rec_registry_reader import checked_dir,decode,read_private
from rec_transaction_journal import canonical,digest

NAME='rec-authority-revocations.jsonl'
PURPOSE='DSIG-REC-AUTHORITY-REVOCATIONS-V1'
ROLES=('rehearsal','operational','business')
REASONS=('rotation','compromise','loss','provisioning-error')
PIN=r'[0-9a-f]{64}'
ENTRY={'sequence','previous','role','pin','reason','revoked_at','hash'}


def seal(body):
    return dict(body,hash=digest(body))


def genesis(created_at):
    timestamp(created_at)
    return canonical(seal(dict(purpose=PURPOSE,created_at=created_at)))


def entry(records,*,role,pin,reason,revoked_at):
    line=canonical(seal(dict(sequence=len(records),previous=records[-1]['hash'],role=role,pin=pin,
                             reason=reason,revoked_at=revoked_at)))
    parse(b''.join(canonical(r) for r in records)+line)
    return line


def parse(raw):
    """Return the hash-chained records, genesis first; raise ValueError otherwise."""
    if not isinstance(raw,bytes) or not raw.endswith(b'\n'):
        raise ValueError('incomplete revocation list')
    records,pins=[],set()
    for line in raw[:-1].split(b'\n'):
        record=decode(line)
        if (not isinstance(record,dict) or canonical(record)!=line+b'\n'
                or record.get('hash')!=digest({k:v for k,v in record.items() if k!='hash'})):
            raise ValueError('revocation record')
        if not records:
            if set(record)!={'purpose','created_at','hash'} or record['purpose']!=PURPOSE:
                raise ValueError('revocation genesis')
            timestamp(record['created_at'])
        else:
            if (set(record)!=ENTRY or type(record['sequence']) is not int
                    or record['sequence']!=len(records) or record['previous']!=records[-1]['hash']
                    or record['role'] not in ROLES or record['reason'] not in REASONS
                    or not isinstance(record['pin'],str) or not re.fullmatch(PIN,record['pin'])
                    or record['pin'] in pins):
                raise ValueError('revocation entry')
            timestamp(record['revoked_at'])
            pins.add(record['pin'])
        records.append(record)
    return records


def revoked(records):
    return {r['pin'] for r in records[1:]}


def review(directory,pins,owner=0,*,expected_head=None):
    """PASS only when every given pin is absent from an intact list; a pin revoked
    under any role is refused for all roles. pins: role->pin mapping or sequence."""
    result=dict(status='BLOCKED',scope='authority_revocation_review',revocation_head=None,
                revoked_pins=[],operational_permit=False,production_authorized=False)
    try:
        values=list(pins.values()) if isinstance(pins,dict) else list(pins)
        if (isinstance(pins,(str,bytes)) or not values or isinstance(pins,dict) and not set(pins)<=set(ROLES)
                or any(not isinstance(p,str) or not re.fullmatch(PIN,p) for p in values)
                or len(set(values))!=len(values)):
            return result
        path=Path(directory)
        if not path.is_absolute() or path.resolve()!=path:
            return result
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            checked_dir(fd,owner)
            raw=read_private(fd,NAME,owner)
            records=parse(raw)
            if read_private(fd,NAME,owner)!=raw:
                return result
        finally:
            os.close(fd)
        head=records[-1]['hash']
        hit=sorted(set(values)&revoked(records))
        result.update(revocation_head=head,revoked_pins=hit)
        if not hit and (expected_head is None or expected_head==head):
            result['status']='PASS'
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError):
        pass
    return result
