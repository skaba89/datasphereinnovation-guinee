"""Strict image identity gate for REC qualification, not an activation permit.

Same source commit is insufficient. Require the exact CI image ID and inspect
the locally available image twice. Supplied evidence is not independently
authenticated by this pure review; callers must obtain it from the CI transport.
"""
import json
import re
import subprocess
from rec_live_preflight import DOCKER,command
from rec_promotion_plan import manifest_config
from rec_transaction_journal import digest

FLAGS=dict(operational_permit=False,production_authorized=False,
           startup_authorized=False,activation_executed=False,
           provenance_authenticated=False,live_state_verified=False)


def review(manifest,config,ci_report,image_report,*,invoke=command):
    checks=dict.fromkeys(('manifest','ci_evidence','local_content','exact_image','inspection','stable'),False)
    result=dict(status='BLOCKED',scope='rec_ci_image_identity_review',checks=checks,
                image_identity_matches=False,**FLAGS)
    try:
        manifest_config(manifest,config)
        checks['manifest']=True
        commit=manifest['git_commit']
        image=manifest['image_id']
        q=manifest['qualification']
        checks['ci_evidence']=(ci_report['status']=='PASS'
            and ci_report['scope']=='ci_evidence_chain_review'
            and ci_report['checks']==dict(metadata=True,archive=True,stable_evidence=True)
            and all(v is True for v in ci_report['checks'].values())
            and ci_report['metadata_authenticated'] is True
            and ci_report['artifact_bytes_verified'] is True
            and ci_report['git_commit']==commit
            and type(ci_report['run_id']) is int and ci_report['run_id']>0
            and ci_report['run_id']==q['ci_run_id']
            and type(ci_report['run_attempt']) is int and ci_report['run_attempt']>0
            and type(ci_report['artifact_id']) is int and ci_report['artifact_id']>0
            and bool(re.fullmatch(r'sha256:[0-9a-f]{64}',ci_report['archive_sha256']))
            and bool(re.fullmatch(r'[0-9a-f]{64}',ci_report['report_sha256']))
            and all(ci_report[k] is False for k in ('operational_permit','production_authorized','activation_executed')))
        checks['local_content']=(image_report['status']=='PASS'
            and image_report['git_commit']==commit and image_report['image_id']==image
            and image_report['qualification_local'] is True and image_report['ci_local'] is False
            and image_report['revision_required'] is True and image_report['production_authorized'] is False
            and image_report['checks']==dict.fromkeys(
                ('source_manifest','immutable_reference','image_identity','content_matches','revision'),'PASS'))
        checks['exact_image']=ci_report['ci_image_id']==image
        if not all(checks[k] for k in ('manifest','ci_evidence','local_content','exact_image')):
            return result
        def inspect():
            rows=json.loads(invoke([DOCKER,'image','inspect',image]))
            if type(rows) is not list or len(rows)!=1:
                raise ValueError('unexpected image inspection')
            obj=rows[0]
            cfg=obj['Config']
            labels=cfg.get('Labels') or {}
            if (obj['Id']!=image or cfg['User']!='10001:10001' or cfg.get('Volumes')
                or labels.get('org.opencontainers.image.revision')!=commit
                or labels.get('com.dsig.image.role')=='test-only'):
                raise ValueError('image rejected')
            return digest(obj)
        first=inspect()
        checks['inspection']=True
        checks['stable']=inspect()==first
        if all(checks.values()):
            result.update(status='PASS',image_identity_matches=True,git_commit=commit,
                          image_id=image,ci_report_sha256=digest(ci_report),
                          local_report_sha256=digest(image_report),inspection_sha256=first)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OSError,subprocess.SubprocessError):
        pass
    return result
