"""Read-only review of protected resources after a rehearsal replacement."""
from rec_transaction_journal import validate,digest
from rec_protected_inventory_journal import FLAGS
from rec_protected_service_inventory import compare as compare_containers
from rec_protected_docker_resources import compare as compare_resources

def review(record,baseline,after_containers,after_resources,*,expected_baseline_sha256,new_cid):
    result=dict(status='BLOCKED',scope='postactivation_inventory_rehearsal',**FLAGS)
    try:
        if validate(record)!='VERIFYING' or digest(baseline)!=expected_baseline_sha256:
            return result
        if (baseline['transaction_id']!=record['transaction_id']
            or baseline['source']!=record['source'] or baseline['target']!=record['target']
            or any(baseline[k] is not False for k in FLAGS)):
            return result
        event=next(e for e in record['events'] if e['state']=='ACTIVATING')
        if event['previous']!=baseline['authorized_head'] or event['evidence_sha256']!=expected_baseline_sha256:
            return result
        old=baseline['source_container_id']
        if old==new_cid:
            return result
        a=compare_containers(baseline['containers'],after_containers,expected_old=old,expected_new=new_cid)
        b=compare_resources(baseline['resources'],after_resources,expected_old=old,expected_new=new_cid)
        if a['status']=='PASS' and b['status']=='PASS':
            result.update(status='PASS',baseline_sha256=expected_baseline_sha256,
                          journal_head=record['head'],observations_sha256=digest([after_containers,after_resources]))
    except (ValueError,TypeError,KeyError,AttributeError,StopIteration):
        pass
    return result
