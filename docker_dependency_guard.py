"""Extend cleanup review with an explicit observed container inventory."""
import re
from docker_cleanup_guard import evaluate as check_plan

def review(targets,protected,containers):
    result=check_plan(targets,protected)
    if not isinstance(containers,list) or not containers or len(containers)>10000:
        raise ValueError("container inventory required")
    ids=set()
    images=set()
    for c in containers:
        if not isinstance(c,dict):
            raise ValueError("invalid inventory entry")
        cid,image=c.get("Id"),c.get("Image")
        if (not isinstance(cid,str) or not re.fullmatch(r"[a-f0-9]{64}",cid)
            or not isinstance(image,str) or not re.fullmatch(r"sha256:[a-f0-9]{64}",image)
            or cid in ids):
            raise ValueError("invalid inventory identity")
        ids.add(cid)
        images.add(image)
    if not set(protected["container"])<=ids:
        raise ValueError("protected container missing from inventory")
    for t in targets:
        if t["kind"]=="image" and t["id"] in images:
            raise ValueError("image referenced by an existing container")
    return dict(result,observed_containers=len(ids),inventory_authenticated=False)
