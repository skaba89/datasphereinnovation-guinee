"""Classify observations without authorizing recovery or claiming live proof."""
import re

def classify(report):
    result=dict(status='BLOCKED',action='MANUAL_REQUIRED',scope='recovery_diagnostic_matrix',
                automatic_resume=False,rollback_executed=False,production_authorized=False)
    try:
        if (report['scope']!='recovery_runtime_position' or report['status']!='BLOCKED'
            or report['action']!='MANUAL_REQUIRED'
            or any(report[k] is not False for k in ('automatic_resume','rollback_executed','production_authorized'))
            or not re.fullmatch(r'[0-9a-f]{64}',report['observation_sha256'])
            or not re.fullmatch(r'[0-9a-f]{64}',report['journal_head'])):
            return result
        state=report['journal_state']
        pointer,runtime=report['pointer_position'],report['runtime_position']
        if pointer not in ('SOURCE','TARGET') or runtime not in ('SOURCE','TARGET'):
            return result
        if state=='COMMITTED':
            diagnosis='TERMINAL_CONSISTENT' if pointer==runtime=='TARGET' else 'TERMINAL_DIVERGENCE'
        elif state in ('ROLLED_BACK','ABORTED'):
            diagnosis='TERMINAL_CONSISTENT' if pointer==runtime=='SOURCE' else 'TERMINAL_DIVERGENCE'
        elif state in ('ACTIVATING','VERIFYING','ROLLBACK_REQUIRED'):
            diagnosis='POINTER_RUNTIME_DIVERGENCE' if pointer!=runtime else 'INTERRUPTED_REVIEW_REQUIRED'
        elif state in ('PREPARED','BACKUP_VERIFIED','AUTHORIZED','MANUAL_REQUIRED'):
            diagnosis='MANUAL_REVIEW_REQUIRED'
        else:
            return result
        result.update(diagnosis=diagnosis,journal_head=report['journal_head'])
    except (TypeError,ValueError,KeyError,AttributeError):
        pass
    return result
