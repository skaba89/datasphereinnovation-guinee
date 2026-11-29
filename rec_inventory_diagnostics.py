"""Read-only diff of already captured protected snapshots; never grants a permit."""
from rec_protected_service_inventory import compare

FIELDS={'image','name_sha256','started_at','status','running','restart_count','topology_sha256'}

def diagnose(before,after,*,expected_old,expected_new):
    result=dict(status='BLOCKED',scope='protected_inventory_diagnostic',operational_permit=False,
                production_authorized=False,activation_executed=False)
    try:
        a,b=before['protected'],after['protected']
        if type(a) is not dict or type(b) is not dict:
            return result
        if any(type(v) is not dict or set(v)!=FIELDS for v in list(a.values())+list(b.values())):
            return result
        comparison=compare(before,after,expected_old=expected_old,expected_new=expected_new)
        modified=[sorted(k for k in FIELDS if a[cid][k]!=b[cid][k]) for cid in sorted(set(a)&set(b)) if a[cid]!=b[cid]]
        result.update(status=comparison['status'],added_count=len(set(b)-set(a)),
                      removed_count=len(set(a)-set(b)),modified_count=len(modified),
                      modified_fields=sorted(modified))
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
