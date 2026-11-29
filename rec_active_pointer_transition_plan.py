"""Pure compare-and-swap plan for an isolated rehearsal; never writes a pointer."""
from rec_transaction_journal import validate,digest
from rec_registry_reader import sha

def review(registry,record,*,expected_head,expected_pointer_sha256,post_report):
    result=dict(status='BLOCKED',scope='active_pointer_rehearsal_plan',
                registry_modified=False,operational_permit=False,
                production_authorized=False,activation_executed=False)
    try:
        if validate(record)!='VERIFYING' or record['head']!=expected_head:
            return result
        pointer,raw=registry.active()
        if sha(raw)!=expected_pointer_sha256 or pointer['active_release']!=record['source']:
            return result
        if (post_report['status']!='PASS' or post_report['journal_head']!=expected_head
            or post_report['operational_permit'] is not False
            or post_report['activation_executed'] is not False
            or post_report['production_authorized'] is not False):
            return result
        entries=registry.inventory()
        if not {record['source'],record['target']} <= {x['release_id'] for x in entries}:
            return result
        source=registry.release(record['source'])
        target=registry.release(record['target'])
        if source[0]['image_id']==target[0]['image_id']:
            return result
        if registry.active()[1]!=raw or registry.inventory()!=entries or registry.release(record['source'])!=source or registry.release(record['target'])!=target:
            return result
        proposed=dict(schema_version=1,active_release=record['target'],previous_release=record['source'],
                      environment='REC',production_authorized=False)
        result.update(status='PASS',expected_pointer_sha256=sha(raw),
                      proposed_pointer=proposed,proposed_pointer_sha256=digest(proposed),
                      post_report_sha256=digest(post_report),journal_head=expected_head)
    except (ValueError,OSError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
