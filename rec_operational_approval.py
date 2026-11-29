"""Validate the proposed REC operational signature contract only.
No permit, ledger consumption, journal transition or Docker mutation is implemented.
Caller must independently provision distinct authority pins and expected bindings.
"""
import base64
import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from prod_authorization import canonical, timestamp

PURPOSE = 'DSIG-REC-OPERATIONAL-PROMOTION-V1'
PATTERNS = dict(transaction_id=r'[0-9a-f]{32}', source=r'[0-9a-f]{40}',
                target=r'[0-9a-f]{40}', image_id=r'sha256:[0-9a-f]{64}',
                config_sha256=r'[0-9a-f]{64}', backup_sha256=r'[0-9a-f]{64}',
                evidence_sha256=r'[0-9a-f]{64}', journal_head=r'[0-9a-f]{64}',
                nonce=r'[0-9a-f]{64}', rehearsal_approval_sha256=r'[0-9a-f]{64}',
                protected_inventory_sha256=r'[0-9a-f]{64}',
                qualification_sha256=r'[0-9a-f]{64}', source_container_id=r'[0-9a-f]{64}',
                source_generation_sha256=r'[0-9a-f]{64}')
FIELDS = set(PATTERNS) | {'schema','purpose','environment','issued_at','expires_at'}
MAX_VALIDITY = timedelta(minutes=10)


def verify(envelope, public_key, *, approved_pin, rehearsal_pin, expected, now=None):
    """Expected bindings and REC authority pin must be independently established."""
    checks = dict.fromkeys(('authority','format','binding','validity','signature'),False)
    try:
        if (not isinstance(public_key,bytes) or len(public_key)!=32
                or not isinstance(approved_pin,str)
                or not isinstance(rehearsal_pin,str) or not re.fullmatch(r'[0-9a-f]{64}',rehearsal_pin)
                or approved_pin==rehearsal_pin
                or not hmac.compare_digest(hashlib.sha256(public_key).hexdigest(),approved_pin)):
            raise ValueError('authority')
        checks['authority']=True
        if not isinstance(envelope,dict) or set(envelope)!={'payload','signature'}:
            raise ValueError('envelope')
        p=envelope['payload']
        if (not isinstance(p,dict) or set(p)!=FIELDS or type(p['schema']) is not int
                or p['schema']!=1 or p['purpose']!=PURPOSE or p['environment']!='REC'
                or not isinstance(expected,dict) or set(expected)!=set(PATTERNS)
                or p['source']==p['target']):
            raise ValueError('payload')
        for key,pattern in PATTERNS.items():
            if not isinstance(p[key],str) or not re.fullmatch(pattern,p[key]):
                raise ValueError('binding format')
        checks['format']=True
        checks['binding']=all(p[key]==expected[key] for key in PATTERNS)
        issued,expires=timestamp(p['issued_at']),timestamp(p['expires_at'])
        current=now if now is not None else datetime.now(timezone.utc)
        checks['validity']=issued<=current<expires and timedelta(0)<expires-issued<=MAX_VALIDITY
        signature=base64.b64decode(envelope['signature'],validate=True)
        if len(signature)!=64:
            raise ValueError('signature')
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature,canonical(p))
        checks['signature']=True
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,InvalidSignature):
        pass
    return dict(status='PASS' if all(checks.values()) else 'FAIL',checks=checks,
                scope='operational_signature_contract_only',nonce_consumed=False,
                operational_permit=False,
                activation_authorized=False,activation_executed=False,
                startup_authorized=False,production_authorized=False)
