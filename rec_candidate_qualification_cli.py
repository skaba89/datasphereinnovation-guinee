"""Explicit isolated candidate qualification; never promotes the live REC."""
import argparse
import json
import os
import re
from pathlib import Path
from rec_registry_cli import REGISTRY, LOCK
from rec_authorized_candidate_qualification import qualify

JOURNAL=Path('/etc/dsig-rec/transactions')

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-head',required=True)
    args=parser.parse_args(argv)
    if not re.fullmatch(r'[0-9a-f]{64}',args.expected_head):
        parser.error('invalid journal head')
    if os.geteuid()!=0:
        report=dict(status='BLOCKED',reason='root_required',operational_permit=False,
                    production_authorized=False,activation_executed=False)
    else:
        report=qualify(registry=REGISTRY,lock=LOCK,journal=JOURNAL,expected_head=args.expected_head)
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status']=='PASS' else 1

if __name__=='__main__':
    raise SystemExit(main())
