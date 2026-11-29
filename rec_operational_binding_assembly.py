"""Read-only binding assembly, not authorization or independent proof of provenance.

Caller supplies the already independently verified qualification digest and
historical approval report under the cooperative lock. Never consumes a nonce.
"""
import re
from rec_transaction_journal import validate
from rec_operational_evidence_contract import review

def assemble(record,target,receipt,source_report,historical_report,*,qualification_sha256,nonce):
    result=dict(status='BLOCKED',scope='operational_binding_assembly',operational_permit=False,
                activation_executed=False,production_authorized=False)
    try:
        from rec_transaction_journal import digest
        if validate(record)!='AUTHORIZED' or target['release_id']!=record['target']:
            return result
        if (digest(receipt)!=record['events'][1]['evidence_sha256']
            or receipt['transaction_id']!=record['transaction_id']
            or receipt['source']!=record['source'] or receipt['target']!=record['target']):
            return result
        if (source_report['status']!='PASS' or source_report['scope']!='operational_source_measurement'
            or source_report['transaction_id']!=record['transaction_id']
            or source_report['journal_head']!=record['head']
            or source_report['source_container_id']!=receipt['container_id']):
            return result
        if (historical_report['status']!='PASS' or historical_report['scope']!='historical_rehearsal_approval_review'
            or set(historical_report['checks'])!={'journal','receipt','envelope','signature','consumed'}
            or not all(v is True for v in historical_report['checks'].values())):
            return result
        if any(r[k] is not False for r in (source_report,historical_report)
               for k in ('operational_permit','production_authorized','activation_executed')):
            return result
        bindings=dict(transaction_id=record['transaction_id'],source=record['source'],target=record['target'],
            image_id=target['image_id'],config_sha256=target['configuration_sha256'],
            backup_sha256=receipt['archive_sha256'],evidence_sha256=record['events'][0]['evidence_sha256'],
            journal_head=record['head'],nonce=nonce,rehearsal_approval_sha256=record['events'][2]['evidence_sha256'],
            protected_inventory_sha256=source_report['protected_inventory_sha256'],
            qualification_sha256=qualification_sha256,source_container_id=source_report['source_container_id'],
            source_generation_sha256=source_report['source_generation_sha256'])
        if review(bindings,expected=bindings.copy())['status']!='PASS':
            return result
        result.update(status='PASS',bindings=bindings,source_report_sha256=digest(source_report),
                      historical_report_sha256=digest(historical_report),independent_verification_required=True)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
