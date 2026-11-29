"""Read-only end-to-end CI evidence review, never an activation permit."""
import http.client
import re

from rec_ci_readonly_client import retrieve
from rec_ci_artifact_download import download_verified
from rec_ci_run_verification import positive
from rec_isolated_docker_lifecycle import exact_result


def review(token,*,commit,run_id,attempt,connection_factory=http.client.HTTPSConnection):
    checks=dict(metadata=False,archive=False,stable_evidence=False)
    result=dict(status='BLOCKED',scope='ci_evidence_chain_review',checks=checks,
                metadata_authenticated=False,artifact_bytes_verified=False,
                provenance_authenticated=False,vps_image_equivalence_verified=False,
                operational_permit=False,production_authorized=False,activation_executed=False)
    if (not isinstance(commit,str) or not re.fullmatch(r'[0-9a-f]{40}',commit)
        or not positive(run_id) or not positive(attempt)):
        return result
    args=dict(commit=commit,run_id=run_id,attempt=attempt,connection_factory=connection_factory)
    try:
        first=retrieve(token,**args)
        checks['metadata']=first['status']=='PASS'
        if not checks['metadata']:
            return result
        archive=download_verified(token,artifact_id=first['artifact_id'],
            expected_size=first['artifact_size'],expected_digest=first['artifact_digest'],**args)
        checks['archive']=(archive['status']=='PASS' and archive['artifact_bytes_verified'] is True
            and archive['git_commit']==commit and archive['run_id']==run_id
            and archive['run_attempt']==attempt and archive['archive_sha256']==first['artifact_digest'])
        if not checks['archive']:
            return result
        second=retrieve(token,**args)
        checks['stable_evidence']=exact_result(first,second)
        if not checks['stable_evidence']:
            return result
        authenticated=(connection_factory is http.client.HTTPSConnection
                       and first['metadata_authenticated'] is True
                       and second['metadata_authenticated'] is True)
        result.update(status='PASS',metadata_authenticated=authenticated,
            artifact_bytes_verified=True,git_commit=commit,run_id=run_id,run_attempt=attempt,
            artifact_id=first['artifact_id'],archive_sha256=archive['archive_sha256'],
            report_sha256=archive['report_sha256'],ci_image_id=archive['ci_image_id'])
        # API retrieval is not a signed build attestation. Never claim image
        # equivalence or grant an operational permit on this basis.
    except Exception:
        pass
    return result
