"""Operator recovery report, without restart, rollback or registry writes."""
import json
import os
from pathlib import Path
from rec_registry_cli import REGISTRY, LOCK
from rec_recovery_runtime_position import review
from rec_recovery_diagnostic_matrix import classify

JOURNAL=Path('/etc/dsig-rec/transactions')

def main():
    if os.geteuid()!=0:
        report=dict(status='BLOCKED',action='MANUAL_REQUIRED',reason='root_required',
                    automatic_resume=False,production_authorized=False)
    else:
        observed=review(registry=REGISTRY,lock=LOCK,journal=JOURNAL)
        report=classify(observed)
    print(json.dumps(report,sort_keys=True))
    # Even a consistent terminal observation does not authorize an action.
    return 1

if __name__=='__main__':
    raise SystemExit(main())
