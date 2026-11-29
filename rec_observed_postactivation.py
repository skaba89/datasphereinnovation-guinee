"""Read-only runtime evidence; never grants an activation permit."""
from rec_live_preflight import preflight, inspect, REC, command
from rec_transaction_journal import validate, digest
import subprocess

def collect(record, manifest, raw, canonical_raw, *, invoke=command):
    result=dict(status='BLOCKED',scope='observed_postactivation',operational_permit=False,
                production_authorized=False,activation_executed=False)
    try:
        if validate(record)!='VERIFYING' or manifest['release_id']!=record['target']:
            return result
        before=inspect(REC,invoke)
        report=preflight(manifest,raw,canonical_raw,invoke=invoke)
        after=inspect(REC,invoke)
        if (report['status']!='PASS' or not all(v is True for v in report['checks'].values())
            or before['Id']!=after['Id'] or before['Image']!=after['Image']
            or after['Image']!=manifest['image_id']
            or before['State']['StartedAt']!=after['State']['StartedAt']):
            return result
        result.update(status='PASS',transaction_id=record['transaction_id'],
                      journal_head=record['head'],container_id=after['Id'],
                      image_id=after['Image'],runtime_report_sha256=digest(report))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.SubprocessError):
        pass
    return result
