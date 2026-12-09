"""Pure cleanup plan validator. Never executes Docker commands."""
import re

def evaluate(targets, protected):
    # Only explicit full IDs, no global prune, volume removal or force.
    if not isinstance(targets,list) or not targets or len(targets)>100:
        raise ValueError("invalid targets")
    if not isinstance(protected,dict) or set(protected)!={"container","image"}:
        raise ValueError("protected inventory required")
    pattern={"container":r"[0-9a-f]{64}","image":r"sha256:[0-9a-f]{64}"}
    for kind, ids in protected.items():
        if not isinstance(ids,list) or not ids or any(not isinstance(i,str) or not re.fullmatch(pattern[kind],i) for i in ids):
            raise ValueError("invalid protected inventory")
    seen=set()
    for target in targets:
        if not isinstance(target,dict) or set(target)!={"kind","id"}:
            raise ValueError("invalid target")
        kind, ident=target["kind"],target["id"]
        if kind not in pattern or not isinstance(ident,str) or not re.fullmatch(pattern[kind],ident):
            raise ValueError("explicit full ID required")
        if (kind,ident) in seen or ident in protected[kind]:
            raise ValueError("duplicate or protected target")
        seen.add((kind,ident))
    return {"status":"REVIEW_REQUIRED","target_count":len(seen),"deletion_authorized":False,"production_authorized":False}
