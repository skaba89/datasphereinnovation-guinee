"""Validate a proposed case study without granting publication."""
import re
def review(record):
    keys={"title","client_permission_sha256","measurement_evidence_sha256","reviewer"}
    if not isinstance(record,dict) or set(record)!=keys:
        raise ValueError("case study evidence required")
    for k in ("title","reviewer"):
        if not isinstance(record[k],str) or not 0<len(record[k].strip())<=180:
            raise ValueError("invalid review text")
    for k in ("client_permission_sha256","measurement_evidence_sha256"):
        if not isinstance(record[k],str) or not re.fullmatch(r"[a-f0-9]{64}",record[k]):
            raise ValueError("evidence digest required")
    return {"status":"REVIEW_REQUIRED","evidence_authenticated":False,"publication_authorized":False}
