"""Bind a successful hosted synthetic Docker report to CI metadata.

Hashes detect changes against a trusted digest, not authenticity. A CI image
is not assumed identical to an independently built VPS image.
"""
import hashlib
import json
import re

from rec_isolated_docker_lifecycle import exact_result

LIFECYCLE=dict(status='PASS',scope='isolated_consolidated_lifecycle',
    checks=dict.fromkeys(('plan','image','created','inspection','probe','cleanup'),True),
    cleanup_independently_verified=True,manual_review_required=False,
    operational_permit=False,live_state_verified=False,activation_authorized=False,
    activation_executed=False,startup_authorized=False,production_authorized=False)


def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key]=value
    return result


def bind(raw,*,revision,image,repository,run_id,attempt,event,ref):
    if (not re.fullmatch(r'[0-9a-f]{40}',revision)
        or not re.fullmatch(r'sha256:[0-9a-f]{64}',image)
        or repository!='skaba89/datasphereinnovation-guinee'
        or not re.fullmatch(r'[1-9][0-9]{0,19}',run_id)
        or not re.fullmatch(r'[1-9][0-9]{0,9}',attempt)
        or not ((event=='push' and ref=='refs/heads/main') or
                (event=='pull_request' and re.fullmatch(r'refs/pull/[1-9][0-9]*/merge',ref)))
        or not isinstance(raw,bytes) or len(raw)>65536):
        raise ValueError('invalid CI identity')
    report=json.loads(raw,object_pairs_hook=unique)
    expected=dict(revision=revision,image_id=image,scope='github_hosted_synthetic_docker',
        existing_inventory_unchanged=True,fixture_journal=True,lifecycle=LIFECYCLE,
        production_authorized=False,activation_executed=False)
    if not exact_result(report,expected):
        raise ValueError('qualification rejected')
    return dict(schema_version=1,scope='ci_synthetic_docker_evidence',
        repository=repository,git_commit=revision,ci_image_id=image,run_id=run_id,
        run_attempt=attempt,event=event,ref=ref,workflow='ci.yml',job='docker-smoke',
        report_sha256=hashlib.sha256(raw).hexdigest(),business_checks=33,security_tests=25,
        report_validated=True,exact_main_push=(event=='push'),
        workflow_success_verified=False,provenance_authenticated=False,
        vps_image_equivalence_verified=False,operational_permit=False,
        production_authorized=False,activation_executed=False)
