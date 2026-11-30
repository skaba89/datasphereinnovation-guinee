"""Authenticate a candidate-bound business document; does not execute business probes."""
import base64
import hashlib
import hmac
import re
from datetime import datetime,timezone,timedelta
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from prod_authorization import canonical,timestamp
from rec_business_evidence import review as document
from rec_transaction_journal import digest

def review(envelope,public_key,*,trusted_pin,operational_pin,rehearsal_pin,expected):
    result=dict(status='BLOCKED',scope='signed_business_evidence',operational_permit=False,production_authorized=False,live_business_verified=False)
    try:
        pins=(trusted_pin,operational_pin,rehearsal_pin)
        if (any(not isinstance(p,str) or not re.fullmatch(r'[0-9a-f]{64}',p) for p in pins)
            or len(set(pins))!=3 or type(public_key) is not bytes or len(public_key)!=32
            or not hmac.compare_digest(hashlib.sha256(public_key).hexdigest(),trusted_pin)
            or set(envelope)!={'payload','signature'}):
            return result
        payload=envelope['payload']
        if set(payload)!={'purpose','issued_at','expires_at','report'} or payload['purpose']!='DSIG-REC-BUSINESS-EVIDENCE-V1':
            return result
        issued,expires=timestamp(payload['issued_at']),timestamp(payload['expires_at'])
        if not (issued<=datetime.now(timezone.utc)<expires and timedelta(0)<expires-issued<=timedelta(minutes=10)):
            return result
        Ed25519PublicKey.from_public_bytes(public_key).verify(base64.b64decode(envelope['signature'],validate=True),canonical(payload))
        proof=document(payload['report'],**expected)
        if proof['status']!='PASS' or datetime.now(timezone.utc)>=expires:
            return result
        result.update(status='PASS',evidence_sha256=digest(envelope),attestation_authenticated=True,check_count=proof['check_count'])
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,InvalidSignature):
        pass
    return result
