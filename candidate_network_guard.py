"""Supplement candidate recovery checks with actual network attachments."""
from candidate_recovery_guard import validate

def evaluate(container,image,network):
    result=validate(container,image)
    name="dsig-prod-candidate_default"
    attachments=container.get("NetworkSettings",{}).get("Networks")
    if not isinstance(attachments,dict) or set(attachments)!={name}:
        raise ValueError("unexpected network attachment")
    expected=attachments[name].get("NetworkID")
    if (not isinstance(expected,str) or len(expected)!=64 or any(c not in "0123456789abcdef" for c in expected)
        or network.get("Id")!=expected or network.get("Name")!=name
        or network.get("Driver")!="bridge" or network.get("Scope")!="local"
        or (network.get("Labels") or {}).get("com.docker.compose.project")!="dsig-prod-candidate"):
        raise ValueError("candidate network mismatch")
    return dict(result,network_identity_verified=True,external_route_verified=False)
