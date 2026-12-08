"""Local identity capability projection for future federation; never issues credentials."""
import accounts

def capability_contract(role, *, mfa_enabled):
    if not isinstance(role,str) or role not in accounts.ROLES or type(mfa_enabled) is not bool:
        raise ValueError("invalid identity context")
    permissions=accounts.effective_permissions(role,mfa_enabled)
    resources={resource:[method for method in ("GET","POST","PATCH","DELETE")
                         if permissions and accounts.allowed(role,resource,method)]
               for resource in sorted(accounts.RESOURCES)}
    return {"schema_version":1,"role":role,"mfa_required":accounts.mfa_required(role),
            "resources":{k:v for k,v in resources.items() if v},
            "identity_verified":False,"federation_enabled":False,"token_issued":False,
            "authorization_granted":False}
