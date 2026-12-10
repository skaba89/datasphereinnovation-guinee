"""Bind campaign declarations to supplied artifact bytes; not provenance authentication."""
import hashlib
import hmac
from ops_campaign_evidence import evaluate

MAX_ARTIFACT=4*1024*1024

def verify(records,commit,artifacts):
    result=evaluate(records,commit)
    required={wave for wave,status in result["checks"].items() if status=="DECLARED_PASS"}
    if not isinstance(artifacts,dict) or set(artifacts)!=required:
        raise ValueError("exact declared artifact set required")
    for wave,raw in artifacts.items():
        if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_ARTIFACT:
            raise ValueError("invalid artifact")
        if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(),records[wave]["evidence_sha256"]):
            raise ValueError("artifact digest mismatch")
    return dict(result,artifact_digests_verified=True,artifact_count=len(artifacts))
