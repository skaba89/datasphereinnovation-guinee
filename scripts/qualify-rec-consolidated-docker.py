"""CI-only real Docker rehearsal; never uses the installed REC registry.

The journal and source identity are synthetic fixtures, not operational proof.
The target is the actual locally built image, pinned by ID and revision.
"""
import json
import os
import re
import secrets
import sys
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rec_transaction_journal import Journal,digest
from rec_isolated_docker_lifecycle import execute,inventory
from rec_live_preflight import command,DOCKER


def run(revision,image):
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise ValueError('GitHub-hosted CI only')
    if not re.fullmatch(r'[0-9a-f]{40}',revision) or not re.fullmatch(r'sha256:[0-9a-f]{64}',image):
        raise ValueError('immutable identities required')
    if os.environ.get('GITHUB_SHA')!=revision:
        raise ValueError('checkout mismatch')
    before=set(inventory(command))
    old=secrets.token_hex(20)
    source=dict(release_id=old,image_id='sha256:'+secrets.token_hex(32),
                environment='REC',production_authorized=False,startup_authorized=False)
    target=dict(release_id=revision,image_id=image,environment='REC',
                production_authorized=False,startup_authorized=False)
    with tempfile.TemporaryDirectory(prefix='dsig-ci-journal-') as directory:
        with Journal(directory,owner=os.getuid()) as journal:
            record=journal.prepare(old,revision,digest({'fixture':'CI preparation'}))
            record=journal.advance(record['transaction_id'],record['head'],'BACKUP_VERIFIED',
                                   digest({'fixture':'synthetic backup marker'}))
            record=journal.advance(record['transaction_id'],record['head'],'AUTHORIZED',
                                   digest({'fixture':'synthetic authorization marker'}))
            result=execute(record,source,target,expected_head=record['head'],consolidated=True)
    after=set(inventory(command))
    report=dict(revision=revision,image_id=image,scope='github_hosted_synthetic_docker',
                existing_inventory_unchanged=before==after,fixture_journal=True,
                lifecycle=result,production_authorized=False,activation_executed=False)
    print(json.dumps(report,sort_keys=True))
    return 0 if result['status']=='PASS' and result['cleanup_independently_verified'] is True and before==after else 1


if __name__=='__main__':
    try:
        if len(sys.argv)!=3:
            raise ValueError('revision and image required')
        raise SystemExit(run(*sys.argv[1:]))
    except (ValueError,OSError,TypeError,KeyError):
        print(json.dumps({'status':'BLOCKED','scope':'github_hosted_synthetic_docker',
                          'production_authorized':False,'activation_executed':False}))
        raise SystemExit(1)
