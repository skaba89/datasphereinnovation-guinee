"""Redacted readiness summary for REC monitoring consumers."""
from rec_dynamic_alert_policy import TOP,RUNTIME,FLAGS

def summarize(report):
    result=dict(status='FAIL',scope='rec_readiness_summary',failed_checks=[],
                production_authorized=False,automatic_remediation=False)
    if not isinstance(report,dict) or report.get('scope')!='dynamic_rec_monitor':
        return result
    if any(report.get(k) is not False for k in FLAGS):
        return result
    if report.get('status')=='DEFERRED' and report.get('reason')=='deployment_lock_busy':
        result['status']='DEFERRED'
        return result
    checks=report.get('checks')
    runtime=report.get('runtime_checks')
    if not isinstance(checks,dict) or not isinstance(runtime,dict):
        return result
    result['failed_checks']=[name for name in sorted(TOP) if checks.get(name) is not True]
    result['failed_checks']+=['runtime.'+name for name in sorted(RUNTIME) if runtime.get(name) is not True]
    if (report.get('status')=='PASS' and not result['failed_checks']
        and set(checks)==set(TOP) and set(runtime)==set(RUNTIME)):
        result['status']='PASS'
    return result
