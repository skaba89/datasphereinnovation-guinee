"""Verify the two signatures specific to a REC backup key rotation.

Distinct purposes: an image activation or rollback approval is never valid here, nor the reverse.
Single use comes from the caller's journal: the signed journal head changes before any mutation.
"""
import base64
import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from prod_authorization import canonical, timestamp

_HASH = r'[0-9a-f]{64}'
ACTIVATE = 'DSIG-REC-KEY-ROTATION-V1'
ROLLBACK = 'DSIG-REC-KEY-ROTATION-ROLLBACK-V1'
_COMMON = dict(transaction_id=r'[0-9a-f]{32}', release_id=r'[0-9a-f]{40}', image_id=r'sha256:[0-9a-f]{64}',
               key_generation=r'[0-9]{6}', journal_head=_HASH, container_id=_HASH,
               source_config_sha256=_HASH, target_config_sha256=_HASH, volume_sha256=_HASH, nonce=_HASH)
PATTERNS = {ACTIVATE: dict(_COMMON, revision_id=_HASH, backup_sha256=_HASH, runtime_sha256=_HASH),
            ROLLBACK: dict(_COMMON)}
MAX_VALIDITY = timedelta(minutes=10)


def verify(envelope, public_key, *, purpose, approved_pin, other_pins, expected, now=None):
    """``expected`` holds every binding, measured by the caller, except the signer's nonce."""
    result = dict(status='BLOCKED', scope='key_rotation_signature_only', data_restore_authorized=False,
                  production_authorized=False)
    try:
        patterns = PATTERNS[purpose]
        pins = (approved_pin, *other_pins)
        if (type(public_key) is not bytes or len(public_key) != 32 or len(pins) != 3 or len(set(pins)) != 3
                or any(type(p) is not str or not re.fullmatch(_HASH, p) for p in pins)
                or not hmac.compare_digest(hashlib.sha256(public_key).hexdigest(), approved_pin)
                or type(envelope) is not dict or set(envelope) != {'payload', 'signature'}):
            return result
        p = envelope['payload']
        if (type(p) is not dict
                or set(p) != set(patterns) | {'schema', 'purpose', 'environment', 'issued_at', 'expires_at'}
                or type(p['schema']) is not int or p['schema'] != 1 or p['purpose'] != purpose
                or p['environment'] != 'REC'
                or any(type(p[k]) is not str or not re.fullmatch(v, p[k]) for k, v in patterns.items())
                or p['source_config_sha256'] == p['target_config_sha256']
                or set(expected) != set(patterns) - {'nonce'} or any(p[k] != v for k, v in expected.items())):
            return result
        issued, expires = timestamp(p['issued_at']), timestamp(p['expires_at'])
        current = now if now is not None else datetime.now(timezone.utc)
        if not (issued <= current < expires and expires - issued <= MAX_VALIDITY):
            return result
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            base64.b64decode(envelope['signature'], validate=True), canonical(p))
        result['status'] = 'PASS'
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, InvalidSignature):
        pass
    return result
