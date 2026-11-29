"""Pure rehearsal evidence policy. No runtime mutation or authorization."""
import re
from rec_transaction_journal import validate,digest

def review(record,report,*,expected_head,expected_image,expected_container):
    checks=dict(journal=False,identity=False,verification=False)
    result=dict(status='BLOCKED',scope='postactivation_rehearsal_policy',checks=checks,
                live_state_verified=False,operational_permit=False,
                production_authorized=False,activation_executed=False)
    try:
        checks['journal']=validate(record)=='VERIFYING' and record['head']==expected_head
        checks['identity']=(report['transaction_id']==record['transaction_id']
            and report['journal_head']==expected_head and report['release_id']==record['target']
            and re.fullmatch(r'sha256:[0-9a-f]{64}',expected_image) is not None
            and re.fullmatch(r'[0-9a-f]{64}',expected_container) is not None
            and report['image_id']==expected_image and report['container_id']==expected_container)
        required={'health','ready','sqlite_integrity','runtime_configuration',
                  'protected_containers','protected_resources','monitor','stable_generation'}
        checks['verification']=(report['scope']=='synthetic_postactivation'
            and set(report['checks'])==required and all(v is True for v in report['checks'].values())
            and all(report[k] is False for k in ('production_authorized','activation_executed','operational_permit')))
        if all(checks.values()):
            result.update(status='PASS',report_sha256=digest(report),journal_head=expected_head)
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
