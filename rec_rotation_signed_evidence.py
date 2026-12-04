"""Verify Ed25519 rehearsal approval evidence, never grant runtime authority."""
import re
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from rec_transaction_journal import canonical, digest

DOMAIN = b'DSIG-REC-ROTATION-REHEARSAL-V1\x00'
HASH = r'[0-9a-f]{64}'
BINDINGS = {'revision_id', 'transaction_id', 'current_generation',
            'runtime_generation', 'archive_restore_sha256', 'nonce'}
FIELDS = BINDINGS | {'schema_version', 'environment', 'purpose', 'issued_at', 'expires_at'}


def valid_bindings(value):
    return (type(value) is dict and set(value) == BINDINGS
            and all(type(value[k]) is str and re.fullmatch(HASH, value[k])
                    for k in ('revision_id', 'archive_restore_sha256', 'nonce'))
            and type(value['transaction_id']) is str
            and re.fullmatch(r'[0-9a-f]{32}', value['transaction_id'])
            and all(type(value[k]) is int and 0 <= value[k] < 2**31
                    for k in ('current_generation', 'runtime_generation'))
            and value['current_generation'] == value['runtime_generation'])


def verify_evidence(payload, signature, public_key, *, expected, now):
    blocked = dict(status='BLOCKED', operational_permit=False,
                   activation_executed=False, production_authorized=False)
    try:
        if (type(payload) is not dict or set(payload) != FIELDS
                or not valid_bindings(expected)
                or not valid_bindings({k: payload[k] for k in BINDINGS})
                or any(payload[k] != expected[k] for k in BINDINGS)
                or type(payload['schema_version']) is not int or payload['schema_version'] != 1
                or payload['environment'] != 'REC'
                or payload['purpose'] != 'backup_key_rotation_rehearsal'
                or any(type(v) is not int or not 0 <= v < 2**63
                       for v in (now, payload['issued_at'], payload['expires_at']))
                or not payload['issued_at'] <= now < payload['expires_at']
                or not 0 < payload['expires_at'] - payload['issued_at'] <= 900
                or type(signature) is not bytes or len(signature) != 64
                or type(public_key) is not bytes or len(public_key) != 32):
            return blocked
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, DOMAIN + canonical(payload))
        return dict(blocked, status='PASS', evidence_sha256=digest(payload), nonce=payload['nonce'])
    except (InvalidSignature, ValueError, TypeError, KeyError, OverflowError):
        return blocked
