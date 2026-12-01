"""Verify a separately signed, transaction-bound REC image-only rollback approval.

Single use is enforced by the caller's exclusive attempt marker. A signature is
never permission to restore, delete or recreate the data volume.
"""
import base64
import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from prod_authorization import canonical, timestamp

PURPOSE = 'DSIG-REC-OPERATIONAL-ROLLBACK-V1'
_HASH = r'[0-9a-f]{64}'
PATTERNS = dict(transaction_id=r'[0-9a-f]{32}', source=r'[0-9a-f]{40}', target=r'[0-9a-f]{40}',
                source_image_id=r'sha256:[0-9a-f]{64}', target_image_id=r'sha256:[0-9a-f]{64}',
                journal_head=_HASH, container_id=_HASH, source_config_sha256=_HASH,
                target_config_sha256=_HASH, volume_sha256=_HASH, nonce=_HASH)
FIELDS = set(PATTERNS) | {'schema', 'purpose', 'environment', 'issued_at', 'expires_at'}
MAX_VALIDITY = timedelta(minutes=10)


def verify(envelope, public_key, *, approved_pin, rehearsal_pin, expected, now=None):
    """The caller measures every expected binding except the signer's nonce."""
    checks = dict.fromkeys(('authority', 'format', 'binding', 'validity', 'signature'), False)
    try:
        if (type(public_key) is not bytes or len(public_key) != 32
                or any(not isinstance(p, str) or not re.fullmatch(_HASH, p) for p in (approved_pin, rehearsal_pin))
                or approved_pin == rehearsal_pin
                or not hmac.compare_digest(hashlib.sha256(public_key).hexdigest(), approved_pin)):
            raise ValueError('authority')
        checks['authority'] = True
        if type(envelope) is not dict or set(envelope) != {'payload', 'signature'}:
            raise ValueError('envelope')
        p = envelope['payload']
        if (type(p) is not dict or set(p) != FIELDS or type(p['schema']) is not int or p['schema'] != 1
                or p['purpose'] != PURPOSE or p['environment'] != 'REC'
                or any(type(p[k]) is not str or not re.fullmatch(v, p[k]) for k, v in PATTERNS.items())
                or p['source'] == p['target'] or p['source_image_id'] == p['target_image_id']):
            raise ValueError('payload')
        checks['format'] = True
        checks['binding'] = set(expected) == set(PATTERNS) and all(p[k] == expected[k] for k in PATTERNS)
        issued, expires = timestamp(p['issued_at']), timestamp(p['expires_at'])
        current = now if now is not None else datetime.now(timezone.utc)
        checks['validity'] = issued <= current < expires and expires - issued <= MAX_VALIDITY
        signature = base64.b64decode(envelope['signature'], validate=True)
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, canonical(p))
        checks['signature'] = True
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, InvalidSignature):
        pass
    return dict(status='PASS' if all(checks.values()) else 'FAIL', checks=checks,
                scope='rollback_signature_only', data_restore_authorized=False,
                production_authorized=False)
