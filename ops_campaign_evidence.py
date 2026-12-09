"""Campaign evidence completeness only. Not a signed release gate."""
import re
WAVES=tuple("V"+str(n) for n in range(241,251))

def evaluate(records, commit):
    if not isinstance(commit,str) or not re.fullmatch(r"[0-9a-f]{40}",commit):
        raise ValueError("exact commit required")
    if not isinstance(records,dict) or set(records)!=set(WAVES):
        raise ValueError("all ten waves required")
    checks={}
    for wave in WAVES:
        r=records[wave]
        if not isinstance(r,dict) or set(r)!={"commit","status","evidence_sha256"} or r["commit"]!=commit:
            raise ValueError("invalid wave evidence")
        status=r["status"]
        if status not in ("PASS","FAIL","NOT_RUN"):
            raise ValueError("invalid status")
        digest=r["evidence_sha256"]
        if status=="PASS" and (not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest)):
            raise ValueError("missing evidence digest")
        checks[wave]="DECLARED_PASS" if status=="PASS" else status
    blockers=[k for k,v in checks.items() if v!="DECLARED_PASS"]
    return {"status":"NO_GO" if blockers else "REVIEW_REQUIRED","blockers":blockers,"checks":checks,"evidence_authenticated":False,"production_authorized":False}
