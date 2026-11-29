"""Pure diagnostic classification, not an operational journal or recovery executor."""
import re

HASH=r'[0-9a-f]{64}'
SHA=r'[0-9a-f]{40}'
FIELDS={'environment','source','target','pointer','runtime','stage','ledger','prod_locked','volume_preserved','journal_head'}

def classify(observation,*,expected_head):
    result=dict(status='BLOCKED',action='MANUAL_REQUIRED',scope='operational_recovery_diagnostic',
                automatic_resume=False,operational_permit=False,activation_executed=False,
                rollback_executed=False,data_restore_authorized=False,production_authorized=False)
    try:
        o=observation
        if (type(o) is not dict or set(o)!=FIELDS or o['environment']!='REC'
            or not re.fullmatch(HASH,expected_head) or o['journal_head']!=expected_head
            or any(not re.fullmatch(SHA,o[k]) for k in ('source','target','pointer','runtime'))
            or o['source']==o['target'] or o['prod_locked'] is not True
            or o['volume_preserved'] is not True):
            return result
        source,target=o['source'],o['target']
        if o['stage']=='PREPARED' and o['ledger']=='unused' and o['pointer']==o['runtime']==source:
            result['action']='REVIEW_ABORT_OR_NEW_AUTHORIZATION'
        elif o['stage']=='AUTHORIZED' and o['ledger']=='consumed' and o['pointer']==o['runtime']==source:
            result['action']='REVIEW_ABORT_NO_REPLAY'
        elif o['stage'] in ('ACTIVATING','VERIFYING') and o['ledger']=='consumed' and o['pointer']==source and o['runtime']==target:
            result['action']='REVIEW_TARGET_OR_IMAGE_ONLY_ROLLBACK'
        elif o['stage']=='COMMITTED' and o['ledger']=='consumed' and o['pointer']==o['runtime']==target:
            result['action']='REVIEW_COMMITTED_EVIDENCE'
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
