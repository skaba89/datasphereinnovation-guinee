"""CI artifact writer; no secrets or host registry access."""
import json
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rec_ci_qualification_evidence import bind

def main():
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise ValueError('hosted CI only')
    report,output,image=sys.argv[1:]
    raw=Path(report).read_bytes()
    result=bind(raw,revision=os.environ['GITHUB_SHA'],image=image,
        repository=os.environ['GITHUB_REPOSITORY'],run_id=os.environ['GITHUB_RUN_ID'],
        attempt=os.environ['GITHUB_RUN_ATTEMPT'],event=os.environ['GITHUB_EVENT_NAME'],
        ref=os.environ['GITHUB_REF'])
    with open(output,'x',encoding='utf-8') as stream:
        json.dump(result,stream,sort_keys=True)
        stream.write('\n')

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,KeyError,TypeError):
        print('CI evidence rejected',file=sys.stderr)
        raise SystemExit(1)
