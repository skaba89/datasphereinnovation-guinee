"""Fixed, fail-closed synthetic qualification entry point.

Run only in REC, without inheriting application credentials or database paths.
The business probe uses loopback HTTP; security tests use real handlers with
synthetic fixtures. No operational authorization is issued.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

if __name__=='__main__' and sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

from rec_isolated_application_probe import probe

BUSINESS_KEYS=frozenset("""
health ready schema sqlite_integrity synthetic_data_only invoice_limit
schedule_reconciliation payment_protection receivables_aging manual_reminder
financial_totals contract_registration contract_version_protection mission_creation
mission_duplicate_refused activity_approval mission_arithmetic quote_arithmetic
quote_transmission quote_acceptance quote_version_protection won_opportunity
client_conversion request_conversion conversion_idempotent organization_link
organization_deduplication premature_client_conversion_refused intake
crm_deduplication status_transition authorization_negative optimistic_conflict
""".split())
SECURITY_MODULES=(
    'test_rec_named_auth_qualification',
    'test_rec_rbac_matrix_qualification',
    'test_rec_object_isolation',
    'test_rec_session_lifecycle_qualification',
    'test_rec_saas_isolation',
    'test_rec_reconciliation_qualification',
)
SECURITY_COUNT=25
FLAGS=dict(production_authorized=False,activation_executed=False,operational_permit=False)


def security():
    with tempfile.TemporaryDirectory(prefix='dsig-security-probe-') as directory:
        env=dict(PATH='/usr/local/bin:/usr/bin:/bin',HOME=directory,
                 TMPDIR=directory,DSIG_ENV='REC',DSIG_CONTAINER='0',
                 DSIG_DB=str(Path(directory)/'unused.sqlite3'),PYTHONDONTWRITEBYTECODE='1')
        code="""import json,unittest,io
suite=unittest.defaultTestLoader.loadTestsFromNames(%r)
result=unittest.TextTestRunner(stream=io.StringIO()).run(suite)
print(json.dumps(dict(tests=result.testsRun,success=result.wasSuccessful(),
                      skipped=len(result.skipped),expected_failures=len(result.expectedFailures))))
""" % (list(SECURITY_MODULES),)
        result=subprocess.run([sys.executable,'-B','-c',code],cwd=Path(__file__).resolve().parent,
                              env=env,capture_output=True,check=True,timeout=120)
        return json.loads(result.stdout)


def qualify(*,business_probe=probe,security_probe=security):
    checks=dict(business=False,security=False)
    try:
        if os.environ.get('DSIG_ENV')!='REC':
            raise ValueError('REC only')
        result=business_probe(business=True)
        expected={**dict.fromkeys(BUSINESS_KEYS,True), 'status':'PASS',
                  'production_authorized':False,'activation_executed':False}
        checks['business']=(type(result) is dict and set(result)==set(expected)
            and all(result[k] is v if type(v) is bool else result[k]==v for k,v in expected.items()))
        if not checks['business']:
            raise ValueError('business qualification rejected')
        report=security_probe()
        checks['security']=(type(report) is dict and set(report)=={'tests','success','skipped','expected_failures'}
            and type(report['tests']) is int and report['tests']==SECURITY_COUNT
            and report['success'] is True and type(report['skipped']) is int and report['skipped']==0
            and type(report['expected_failures']) is int and report['expected_failures']==0)
    except Exception:
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',
                scope='consolidated_synthetic_qualification',checks=checks,
                business_checks=len(BUSINESS_KEYS),security_tests=SECURITY_COUNT,
                synthetic_data_only=True,**FLAGS)


if __name__=='__main__':
    result=qualify()
    print(json.dumps(result))
    raise SystemExit(0 if result['status']=='PASS' else 1)
