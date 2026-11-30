"""Read-only image-only rollback command plan. No command execution."""
from rec_rollback_config_review import review as config_review
from rec_replacement_runner_fixture import COMMAND
from rec_transaction_journal import digest

def review(record,source,source_raw,target,target_raw,installed_raw,*,expected_head):
    result=dict(status='BLOCKED',scope='rollback_command_plan_only',operational_permit=False,production_authorized=False,rollback_executed=False)
    try:
        checked=config_review(record,source,source_raw,target,target_raw,installed_raw,expected_head=expected_head)
        if checked['status']!='PASS' or checked['preserve_volume'] is not True or checked['restore_database'] is not False:
            return result
        args=list(COMMAND)
        result.update(status='PASS',journal_head=expected_head,command_plan=args,
            command_plan_sha256=digest(args),image_id=source['image_id'],
            configuration_sha256=checked['proposed_sha256'],preserve_volume=True,restore_database=False,
            independent_authorization_required=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
