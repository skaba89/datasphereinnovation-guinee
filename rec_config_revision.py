"""Immutable configuration revision contract, separate from application release IDs.

Pure planning only. No configuration writes, authorization consumption or Docker calls.
Existing schema-1 registry entries remain immutable. A future executor must bind
the active configuration revision separately and reject historical key generations.
"""
import base64
import copy
import re
from rec_registry_reader import LIMIT, decode, sha
from rec_promotion_plan import manifest_config
from rec_transaction_journal import canonical, digest

KEY = 'DSIG_BACKUP_KEY'
HASH = r'[0-9a-f]{64}'

def key_bytes(value):
    if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{43}=', value):
        raise ValueError('invalid backup key format')
    raw = base64.b64decode(value, altchars=b'-_', validate=True)
    if len(raw) != 32 or base64.urlsafe_b64encode(raw).decode() != value:
        raise ValueError('invalid backup key format')
    return raw

def plan(manifest, source_raw, target_raw, *, installed_raw, generation,
         expected_source_sha256, expected_target_sha256):
    result = dict(status='BLOCKED', scope='configuration_revision_plan',
                  operational_permit=False, production_authorized=False,
                  activation_executed=False)
    try:
        if any(type(raw) is not bytes or not 0 < len(raw) <= LIMIT
               for raw in (source_raw, target_raw, installed_raw)):
            return result
        if (type(generation) is not int or not 1 <= generation < 2**31
            or source_raw != installed_raw or sha(source_raw) != expected_source_sha256
            or sha(target_raw) != expected_target_sha256 or source_raw == target_raw):
            return result
        a, b = decode(source_raw), decode(target_raw)
        manifest_config(manifest, source_raw)
        manifest_config(dict(manifest, configuration_sha256=sha(target_raw)), target_raw)
        x, y = copy.deepcopy(a), copy.deepcopy(b)
        before, after = x['services']['dsig'], y['services']['dsig']
        old, new = key_bytes(before['environment'].pop(KEY)), key_bytes(after['environment'].pop(KEY))
        if old == new or x != y:
            return result
        identity = dict(schema_version=1, environment='REC', purpose='backup_key_rotation',
                        release_id=manifest['release_id'], image_id=manifest['image_id'],
                        source_config_sha256=sha(source_raw), target_config_sha256=sha(target_raw),
                        key_generation=generation, production_authorized=False)
        result.update(status='PASS', revision_id=digest(identity), revision=identity,
                      preserve_volume=True, historical_key_rollback_allowed=False,
                      independent_authorization_required=True)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        pass
    return result

def rollback_key_compatible(current_raw, proposed_raw):
    """Image rollback may not change the active backup key, even to a valid older key."""
    try:
        if any(type(raw) is not bytes or not 0 < len(raw) <= LIMIT
               for raw in (current_raw, proposed_raw)):
            return False
        current, proposed = (decode(raw)['services']['dsig']['environment'][KEY]
                             for raw in (current_raw, proposed_raw))
        return key_bytes(current) == key_bytes(proposed)
    except (ValueError, TypeError, KeyError, AttributeError):
        return False
