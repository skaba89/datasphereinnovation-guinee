"""Read-only integration of runtime and protected inventory reviews.
A PASS is not an activation permit or proof of database integrity.
Caller must retain the deployment lock and independently collect inventories.
"""
from rec_observed_postactivation import collect
from rec_postactivation_inventory_review import review as inventory_review
from rec_transaction_journal import digest, validate
from rec_live_preflight import command

def review(record, manifest, raw, canonical_raw, baseline, after_containers,
           after_resources, *, expected_baseline_sha256, invoke=command):
    result=dict(status='BLOCKED',scope='integrated_postactivation_review',
                operational_permit=False,production_authorized=False,
                activation_executed=False,volume_data_integrity_verified=False)
    try:
        if validate(record)!='VERIFYING':
            return result
        runtime=collect(record,manifest,raw,canonical_raw,invoke=invoke)
        if runtime['status']!='PASS':
            return result
        protected=inventory_review(record,baseline,after_containers,after_resources,
            expected_baseline_sha256=expected_baseline_sha256,new_cid=runtime['container_id'])
        if protected['status']!='PASS' or protected['journal_head']!=record['head']:
            return result
        if collect(record,manifest,raw,canonical_raw,invoke=invoke)!=runtime:
            return result
        result.update(status='PASS',journal_head=record['head'],
                      transaction_id=record['transaction_id'],
                      evidence_sha256=digest([runtime,protected]))
    except (ValueError,TypeError,KeyError,AttributeError,OSError):
        pass
    return result
