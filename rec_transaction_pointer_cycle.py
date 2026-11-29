"""Integrated journal/pointer rehearsal in a private disposable directory.
No caller filesystem paths, real deployment, Docker or authorization.
"""
import os
import tempfile
from pathlib import Path
from rec_transaction_journal import Journal, canonical, digest, validate
from rec_registry_reader import sha, decode

def exercise(*, interrupt_at=None):
    if interrupt_at not in (None,'before_replace','after_replace'):
        raise ValueError('invalid fixture checkpoint')
    result=dict(status='BLOCKED',scope='synthetic_transaction_pointer_cycle',
                production_authorized=False,activation_executed=False,
                installed_registry_modified=False,automatic_resume=False)
    with tempfile.TemporaryDirectory(prefix='dsig-txn-cycle-') as tmp:
        root=Path(tmp)
        source,target='a'*40,'b'*40
        original=canonical(dict(schema_version=1,active_release=source,
            previous_release=None,environment='REC',production_authorized=False))
        proposed=canonical(dict(schema_version=1,active_release=target,
            previous_release=source,environment='REC',production_authorized=False))
        pointer=root/'active.json'
        def durable(path,raw):
            with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        def sync():
            fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        durable(pointer,original)
        sync()
        with Journal(root,owner=os.getuid()) as j:
            record=j.prepare(source,target,digest({'synthetic':True}))
            for state in ('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','VERIFYING'):
                record=j.advance(record['transaction_id'],record['head'],state,digest({'state':state}))
            evidence=digest(dict(head=record['head'],before=sha(original),after=sha(proposed)))
            staged=root/'.staged-pointer'
            durable(staged,proposed)
            if interrupt_at!='before_replace':
                if pointer.read_bytes()!=original:
                    raise ValueError('stale fixture pointer')
                os.replace(staged,pointer)
                sync()
                if interrupt_at is None:
                    record=j.advance(record['transaction_id'],record['head'],'COMMITTED',evidence)
        with Journal(root,owner=os.getuid()) as j:
            persisted=j.read()
            state=validate(persisted)
            current=decode(pointer.read_bytes())['active_release']
            result.update(journal_state=state,pointer_position='SOURCE' if current==source else 'TARGET')
            if interrupt_at is None and state=='COMMITTED' and pointer.read_bytes()==proposed:
                result['status']='PASS'
            else:
                result['manual_review_required']=True
    return result
