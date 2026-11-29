"""Read-only hosted CI review of one completed main-push qualification."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rec_ci_evidence_orchestration import review


def main():
    if (os.environ.get('GITHUB_ACTIONS')!='true'
        or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted'
        or os.environ.get('GITHUB_REPOSITORY')!='skaba89/datasphereinnovation-guinee'):
        raise ValueError('hosted DSIG CI only')
    commit,run_id,attempt=sys.argv[1:]
    result=review(os.environ['DSIG_CI_READ_TOKEN'],commit=commit,
                  run_id=int(run_id),attempt=int(attempt))
    print(json.dumps(result,sort_keys=True))
    return 0 if (result['status']=='PASS' and result['metadata_authenticated'] is True
                 and result['artifact_bytes_verified'] is True
                 and result['operational_permit'] is False) else 1


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except (ValueError,KeyError,OSError,TypeError):
        print('CI evidence review blocked',file=sys.stderr)
        raise SystemExit(1)
