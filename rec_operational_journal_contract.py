"""Pure operational state machine; never persists or authorizes an action."""
import re
import copy
from rec_transaction_journal import digest

TRANSITIONS={
    'PREPARED':{'AUTHORIZED','ABORTED'},
    'AUTHORIZED':{'ACTIVATING','ABORTED'},
    'ACTIVATING':{'VERIFYING','ROLLBACK_REQUIRED','MANUAL_REQUIRED'},
    'VERIFYING':{'COMMITTED','ROLLBACK_REQUIRED','MANUAL_REQUIRED'},
    'ROLLBACK_REQUIRED':{'ROLLED_BACK','MANUAL_REQUIRED'},
    'COMMITTED':set(),'ABORTED':set(),'ROLLED_BACK':set(),'MANUAL_REQUIRED':set()
}
HASH=r'[0-9a-f]{64}'
SHA=r'[0-9a-f]{40}'
FLAGS={'operational_permit':False,'production_authorized':False,'activation_executed':False}

def validate(record):
    if set(record)!={'schema_version','environment','mode','transaction_id','source','target','rehearsal_head','events','head',*FLAGS}:
        raise ValueError('schema')
    if (type(record['schema_version']) is not int or record['schema_version']!=1
        or record['environment']!='REC' or record['mode']!='operational_contract'
        or any(record[k] is not False for k in FLAGS)
        or not re.fullmatch(r'[0-9a-f]{32}',record['transaction_id'])
        or not all(re.fullmatch(SHA,record[k]) for k in ('source','target'))
        or record['source']==record['target'] or not re.fullmatch(HASH,record['rehearsal_head'])):
        raise ValueError('identity')
    previous=digest({k:v for k,v in record.items() if k not in ('events','head')})
    state=None
    if type(record['events']) is not list or not 1<=len(record['events'])<=8:
        raise ValueError('events')
    for i,e in enumerate(record['events']):
        if (set(e)!={'sequence','state','previous','evidence_sha256','hash'}
            or type(e['sequence']) is not int or e['sequence']!=i or e['previous']!=previous
            or not re.fullmatch(HASH,e['evidence_sha256'])
            or e['state'] not in ({'PREPARED'} if state is None else TRANSITIONS[state])
            or e['hash']!=digest({k:v for k,v in e.items() if k!='hash'})):
            raise ValueError('event')
        previous,state=e['hash'],e['state']
    if record['head']!=previous:
        raise ValueError('head')
    return state

def _append(record,state,evidence):
    e=dict(sequence=len(record['events']),state=state,previous=record['head'],evidence_sha256=evidence)
    e['hash']=digest(e)
    record['events'].append(e)
    record['head']=e['hash']
    validate(record)
    return record

def prepare(*,transaction_id,source,target,rehearsal_head,evidence_sha256):
    r=dict(schema_version=1,environment='REC',mode='operational_contract',transaction_id=transaction_id,
           source=source,target=target,rehearsal_head=rehearsal_head,**FLAGS)
    r['head']=digest(r)
    r['events']=[]
    return _append(r,'PREPARED',evidence_sha256)

def propose(record,*,expected_head,state,evidence_sha256):
    validate(record)
    if record['head']!=expected_head:
        raise ValueError('stale head')
    return _append(copy.deepcopy(record),state,evidence_sha256)
