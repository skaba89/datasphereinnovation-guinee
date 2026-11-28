"""Validate a REC backup receipt against a transaction and source generation.
Pure validation only: no backup, restore, or activation is performed here.
"""
import re

SHA = r'[0-9a-f]{64}'
IMAGE = r'sha256:[0-9a-f]{64}'


def validate(receipt, *, transaction_id, source, target, image_id, container_id,
             started_at, archive_sha256):
    checks = dict.fromkeys(('schema','transaction','source_generation','archive','restore','cleanup'),False)
    try:
        checks['schema'] = (set(receipt)=={
            'schema_version','environment','transaction_id','source','target','image_id',
            'container_id','started_at','archive_sha256','encrypted','restore_verified',
            'cleanup_verified','production_authorized','startup_authorized','activation_executed'}
            and type(receipt['schema_version']) is int and receipt['schema_version']==1
            and receipt['environment']=='REC' and all(receipt[k] is False for k in
                ('production_authorized','startup_authorized','activation_executed')))
        checks['transaction'] = (bool(re.fullmatch(r'[0-9a-f]{32}',transaction_id))
            and bool(re.fullmatch(r'[0-9a-f]{40}',source)) and bool(re.fullmatch(r'[0-9a-f]{40}',target))
            and source!=target and receipt['transaction_id']==transaction_id
            and receipt['source']==source and receipt['target']==target)
        checks['source_generation'] = (bool(re.fullmatch(IMAGE,image_id))
            and bool(re.fullmatch(SHA,container_id)) and isinstance(started_at,str) and bool(started_at)
            and receipt['image_id']==image_id and receipt['container_id']==container_id
            and receipt['started_at']==started_at)
        checks['archive'] = (bool(re.fullmatch(SHA,archive_sha256))
            and receipt['archive_sha256']==archive_sha256 and receipt['encrypted'] is True)
        checks['restore'] = receipt['restore_verified'] is True
        checks['cleanup'] = receipt['cleanup_verified'] is True
    except (KeyError,TypeError,ValueError,AttributeError):
        pass
    return {'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,
            'scope':'receipt_validation_only','activation_authorized':False,
            'activation_executed':False,'startup_authorized':False,'production_authorized':False}
