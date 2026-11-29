"""Exercise consumption and journal persistence exclusively with generated fixtures.
No caller-provided paths, installed ledger, authority, registry or runtime access.
"""
import base64
import hashlib
import os
import tempfile
from pathlib import Path
from datetime import datetime,timezone,timedelta
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from prod_authorization import canonical
from rec_registry_cli import exclusive_lock
from rec_operational_approval import PURPOSE
from rec_operational_ledger import initialize,FILENAME
from rec_operational_consumption import consume
from rec_operational_ledger_observation import review as observe
from rec_operational_journal_contract import prepare,validate
from rec_operational_journal_storage import Storage
from rec_operational_consumption_journal_audit import review as audit
from rec_transaction_journal import digest

def rehearse(*,interrupt=False):
    if type(interrupt) is not bool:
        raise ValueError('invalid fixture selector')
    result=dict(status='BLOCKED',scope='isolated_consumption_persistence_fixture',
                operational_permit=False,production_authorized=False,activation_executed=False,
                automatic_resume=False)
    with tempfile.TemporaryDirectory(prefix='dsig-operational-fixture-') as folder:
        root=Path(folder).resolve()
        lock=root/'global.lock'
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        os.close(fd)
        ledger=root/FILENAME
        initialize(ledger)
        key=Ed25519PrivateKey.generate()
        public=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
        pin=hashlib.sha256(public).hexdigest()
        rehearsal_pin=hashlib.sha256(Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)).hexdigest()
        expected=dict(transaction_id='a'*32,source='b'*40,target='c'*40,image_id='sha256:'+'d'*64,
            config_sha256='e'*64,backup_sha256='f'*64,evidence_sha256='1'*64,journal_head='2'*64,nonce='3'*64,
            rehearsal_approval_sha256='4'*64,protected_inventory_sha256='5'*64,qualification_sha256='6'*64,
            source_container_id='7'*64,source_generation_sha256='8'*64)
        now=datetime.now(timezone.utc)
        payload=dict(expected,schema=1,purpose=PURPOSE,environment='REC',
                     issued_at=(now-timedelta(seconds=5)).strftime('%Y-%m-%dT%H:%M:%SZ'),
                     expires_at=(now+timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M:%SZ'))
        envelope=dict(payload=payload,signature=base64.b64encode(key.sign(canonical(payload))).decode())
        args=dict(approved_pin=pin,rehearsal_pin=rehearsal_pin,expected=expected)
        with exclusive_lock(lock,os.getuid()),Storage(root,owner=os.getuid()) as storage:
            record=storage.create(prepare(transaction_id=expected['transaction_id'],source=expected['source'],
                target=expected['target'],rehearsal_head=expected['journal_head'],evidence_sha256=digest(expected)))
            proof=consume(ledger,envelope,public,**args)
            if proof['status']!='PASS' or proof['nonce_consumed'] is not True:
                return result
            consumed=observe(ledger,envelope,public,**args)
            if consumed['status']!='PASS':
                return result
            if not interrupt:
                record=storage.advance(transaction_id=record['transaction_id'],expected_head=record['head'],
                    state='AUTHORIZED',evidence_sha256=digest(consumed))
            checked=audit(storage,ledger,envelope,public,expected_head=record['head'],**args)
            replay=consume(ledger,envelope,public,**args)
            if replay['status']!='FAIL' or replay['nonce_consumed'] is not False:
                return result
            result.update(fixture_nonce_consumed=True,replay_rejected=True,fixture_state=validate(storage.read()),
                          audit_action=checked['action'])
            if not interrupt and checked['status']=='PASS':
                result['status']='PASS'
            elif interrupt and checked['action']=='REVIEW_CONSUMED_BEFORE_JOURNAL':
                result['interruption_detected']=True
    return result
