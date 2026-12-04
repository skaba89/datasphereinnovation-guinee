"""REC transaction journal for isolated rehearsal. No Docker or registry mutation."""
import hashlib
import json
import os
import re
import secrets

from rec_registry_reader import checked_dir, read_private, decode

TRANSITIONS = {
    'PREPARED': {'BACKUP_VERIFIED', 'ABORTED'},
    'BACKUP_VERIFIED': {'AUTHORIZED', 'ABORTED'},
    'AUTHORIZED': {'ACTIVATING', 'ABORTED'},
    'ACTIVATING': {'VERIFYING', 'ROLLBACK_REQUIRED', 'MANUAL_REQUIRED'},
    'VERIFYING': {'COMMITTED', 'ROLLBACK_REQUIRED', 'MANUAL_REQUIRED'},
    'ROLLBACK_REQUIRED': {'ROLLED_BACK', 'MANUAL_REQUIRED'},
    'MANUAL_REQUIRED': set(), 'COMMITTED': set(), 'ROLLED_BACK': set(), 'ABORTED': set(),
}
TERMINAL = {'COMMITTED', 'ROLLED_BACK', 'ABORTED'}
SHA = r'[0-9a-f]{40}'
HASH = r'[0-9a-f]{64}'
NAME = 'transaction.json'


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def validate(record):
    if set(record) != {'schema_version','environment','mode','transaction_id','source','target',
                       'events','head','production_authorized','startup_authorized','activation_executed'}:
        raise ValueError('journal schema')
    if (type(record['schema_version']) is not int or record['schema_version'] != 1
            or record['environment'] != 'REC' or record['mode'] != 'rehearsal'
            or any(record[k] is not False for k in ('production_authorized','startup_authorized','activation_executed'))
            or not re.fullmatch(r'[0-9a-f]{32}', record['transaction_id'])
            or not re.fullmatch(SHA, record['source']) or not re.fullmatch(SHA, record['target'])
            or record['source'] == record['target']):
        raise ValueError('journal identity')
    identity = {k:v for k,v in record.items() if k not in ('events','head')}
    previous = digest(identity)
    state = None
    events = record['events']
    if not isinstance(events,list) or not 1 <= len(events) <= 10:
        raise ValueError('journal events')
    for number,event in enumerate(events):
        if (set(event) != {'sequence','state','evidence_sha256','previous','hash'}
                or type(event['sequence']) is not int or event['sequence'] != number
                or event['previous'] != previous or not re.fullmatch(HASH,event['evidence_sha256'])):
            raise ValueError('journal event')
        target = event['state']
        if (target != 'PREPARED' if state is None else target not in TRANSITIONS[state]):
            raise ValueError('invalid transition')
        if digest({k:v for k,v in event.items() if k != 'hash'}) != event['hash']:
            raise ValueError('journal hash')
        previous, state = event['hash'], target
    if previous != record['head']:
        raise ValueError('journal head')
    return state


def append(record, state, evidence):
    if not re.fullmatch(HASH,evidence):
        raise ValueError('invalid evidence digest')
    event = dict(sequence=len(record['events']),state=state,evidence_sha256=evidence,previous=record['head'])
    event['hash'] = digest(event)
    candidate = dict(record, events=[*record['events'], event], head=event['hash'])
    validate(candidate)
    record['events'].append(event)
    record['head'] = event['hash']
    return record


class Journal:
    """Caller must hold the common deployment lock for all operations."""
    def __init__(self, directory, owner=0):
        self.directory = directory
        self.owner = owner

    def __enter__(self):
        self.fd = os.open(self.directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            checked_dir(self.fd,self.owner)
        except BaseException:
            os.close(self.fd)
            raise
        return self

    def __exit__(self,*args):
        os.close(self.fd)

    def read(self):
        record = decode(read_private(self.fd,NAME,self.owner))
        validate(record)
        return record

    def _write(self, record, *, create=False):
        validate(record)
        temporary = '.journal-' + secrets.token_hex(16)
        fd = os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=self.fd)
        try:
            with os.fdopen(fd,'wb') as stream:
                stream.write(canonical(record))
                stream.flush()
                os.fsync(stream.fileno())
            if create:
                os.link(temporary,NAME,src_dir_fd=self.fd,dst_dir_fd=self.fd,follow_symlinks=False)
                os.unlink(temporary,dir_fd=self.fd)
            else:
                os.replace(temporary,NAME,src_dir_fd=self.fd,dst_dir_fd=self.fd)
            os.fsync(self.fd)
        finally:
            try:
                os.unlink(temporary,dir_fd=self.fd)
            except FileNotFoundError:
                pass

    def prepare(self, source, target, evidence):
        record = dict(schema_version=1,environment='REC',mode='rehearsal',
                      transaction_id=secrets.token_hex(16),source=source,target=target,
                      production_authorized=False,startup_authorized=False,activation_executed=False)
        record['head'] = digest(record)
        record['events'] = []
        append(record,'PREPARED',evidence)
        self._write(record,create=True)
        return record

    def advance(self, transaction_id, expected_head, state, evidence):
        record = self.read()
        if record['transaction_id'] != transaction_id or record['head'] != expected_head:
            raise ValueError('stale transaction')
        append(record,state,evidence)
        self._write(record)
        return record

    def recovery(self):
        record = self.read()
        state = validate(record)
        if state in TERMINAL:
            action = 'ARCHIVE_REVIEW_REQUIRED'
        elif state in ('PREPARED','BACKUP_VERIFIED','AUTHORIZED'):
            action = 'REVALIDATE_OR_ABORT'
        else:
            action = 'INSPECT_RUNTIME_MANUALLY'
        return dict(state=state,action=action,transaction_id=record['transaction_id'],
                    production_authorized=False,startup_authorized=False,activation_executed=False)
