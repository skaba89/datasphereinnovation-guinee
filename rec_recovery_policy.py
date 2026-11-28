"""Conservative recovery decision for interrupted REC rehearsals.

Never starts containers, mutates the active pointer or restores data.
Observations are synthetic only; a real host requires independent measurement.
"""
import re
from rec_transaction_journal import validate

FLAGS = dict(automatic_resume=False, activation_executed=False,
             rollback_executed=False, data_restore_executed=False,
             data_restore_authorized=False, startup_authorized=False,
             production_authorized=False, live_state_verified=False)


def decide(record, observation):
    result = dict(status='BLOCKED', action='MANUAL_REQUIRED',
                  scope='recovery_rehearsal', **FLAGS)
    try:
        state = validate(record)
        if (set(observation) != {'scope','environment','journal_head','active_release',
                                'runtime_release','ledger_state','prod_locked'}
                or observation['scope'] != 'synthetic_rehearsal'
                or observation['environment'] != 'REC'
                or observation['journal_head'] != record['head']
                or observation['prod_locked'] is not True
                or observation['ledger_state'] not in ('unused','consumed','unknown')
                or not re.fullmatch(r'[0-9a-f]{40}',observation['active_release'])
                or not re.fullmatch(r'[0-9a-f]{40}',observation['runtime_release'])):
            return result
        result['journal_state'] = state
        source, target = record['source'], record['target']
        pointer, runtime = observation['active_release'], observation['runtime_release']
        ledger = observation['ledger_state']
        # Rehearsals never change the real pointer or runtime. Any mismatch is ambiguous.
        if pointer != source or runtime != source:
            return result
        if state in ('PREPARED','BACKUP_VERIFIED') and ledger == 'unused':
            result.update(status='PASS',action='REVIEW_ABORT_OR_REVALIDATE')
        elif state == 'BACKUP_VERIFIED' and ledger == 'consumed':
            result.update(status='PASS',action='REVIEW_ABORT_CONSUMED_APPROVAL')
        elif state == 'AUTHORIZED' and ledger == 'consumed':
            result.update(status='PASS',action='REVIEW_ABORT_NO_REPLAY')
        elif state in ('ACTIVATING','VERIFYING','ROLLBACK_REQUIRED') and ledger == 'consumed':
            result.update(action='REVIEW_ROLLBACK_EVIDENCE')
        elif state == 'COMMITTED' and ledger == 'consumed':
            result.update(status='PASS',action='ARCHIVE_REVIEW_REQUIRED')
        elif state == 'ROLLED_BACK' and ledger == 'consumed':
            result.update(status='PASS',action='ARCHIVE_REVIEW_REQUIRED')
        elif state == 'ABORTED' and ledger in ('unused','consumed'):
            result.update(status='PASS',action='ARCHIVE_REVIEW_REQUIRED')
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        pass
    return result
