"""Validate a proposed REC restart policy without applying it."""
import copy

def propose(approved):
    if not isinstance(approved,dict) or approved.get("name")!="dsig-rec" or set(approved.get("services",{}))!={"dsig"}:
        raise ValueError("unexpected REC compose")
    result=copy.deepcopy(approved)
    service=result["services"]["dsig"]
    if service.get("restart","no") not in ("no","unless-stopped"):
        raise ValueError("unexpected current restart policy")
    if service.get("environment",{}).get("DSIG_ENV")!="REC":
        raise ValueError("REC only")
    service["restart"]="unless-stopped"
    return result

def review(approved, proposed):
    if proposed!=propose(approved):
        raise ValueError("non restart policy changes")
    return {"status":"REVIEW_REQUIRED","automatic_remediation":False,"production_authorized":False}
