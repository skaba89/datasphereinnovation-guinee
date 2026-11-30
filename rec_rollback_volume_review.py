"""Read-only volume metadata and runtime identity check; not data integrity proof."""
from rec_protected_docker_resources import inspect_resource,REC_VOLUME
from rec_backup_journal_gate import generation
from rec_transaction_journal import digest
from rec_live_preflight import command
import subprocess

def review(target,*,expected_generation_sha256,expected_volume_sha256,invoke=command):
    result=dict(status='BLOCKED',scope='rollback_volume_metadata_review',operational_permit=False,
                production_authorized=False,rollback_executed=False,volume_data_integrity_verified=False)
    try:
        before=generation(target,invoke)
        if digest(list(before))!=expected_generation_sha256:
            return result
        volume=inspect_resource('volume',REC_VOLUME,invoke)
        if volume['Name']!=REC_VOLUME or digest(volume)!=expected_volume_sha256:
            return result
        if inspect_resource('volume',REC_VOLUME,invoke)!=volume or generation(target,invoke)!=before:
            return result
        result.update(status='PASS',volume_identity_sha256=digest(volume),generation_sha256=digest(list(before)))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
