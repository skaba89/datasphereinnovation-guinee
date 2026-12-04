"""Pure validation of a REC backup-key revision chain against an external anchor.

No storage, authorization, Docker calls or active pointer changes. The caller
must supply a trusted anchor and protect the resulting chain independently.
"""
import re
from rec_transaction_journal import digest

SHA = r'[0-9a-f]{40}'
HASH = r'[0-9a-f]{64}'
FIELDS = {'schema_version', 'environment', 'purpose', 'release_id', 'image_id',
          'source_config_sha256', 'target_config_sha256', 'key_generation',
          'production_authorized'}


def validate_chain(anchor_hash, anchor_generation, entries):
    result = {'status': 'BLOCKED', 'operational_permit': False,
              'activation_executed': False, 'production_authorized': False}
    if (type(anchor_hash) is not str or not re.fullmatch(HASH, anchor_hash)
            or type(anchor_generation) is not int or not 0 <= anchor_generation < 2**31
            or type(entries) is not list or not 1 <= len(entries) <= 1000):
        return result
    current, generation = anchor_hash, anchor_generation
    seen = {current}
    for entry in entries:
        if type(entry) is not dict or set(entry) != {'revision_id', 'revision'}:
            return result
        revision = entry['revision']
        if type(revision) is not dict or set(revision) != FIELDS:
            return result
        if (type(revision['schema_version']) is not int or revision['schema_version'] != 1
                or revision['environment'] != 'REC' or revision['purpose'] != 'backup_key_rotation'
                or revision['production_authorized'] is not False
                or type(revision['release_id']) is not str or not re.fullmatch(SHA, revision['release_id'])
                or type(revision['image_id']) is not str or not re.fullmatch('sha256:'+HASH, revision['image_id'])
                or type(revision['key_generation']) is not int
                or revision['key_generation'] != generation + 1
                or revision['key_generation'] >= 2**31
                or revision['source_config_sha256'] != current):
            return result
        target = revision['target_config_sha256']
        if type(target) is not str or not re.fullmatch(HASH, target) or target in seen:
            return result
        if entry['revision_id'] != digest(revision):
            return result
        seen.add(target)
        current, generation = target, generation + 1
    return dict(result, status='PASS', head_config_sha256=current, key_generation=generation,
                revision_id=entries[-1]['revision_id'])
