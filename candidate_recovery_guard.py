"""Read-only validation of the existing rehearsal container, not startup authority."""
import re

def validate(c, image):
    if not isinstance(image,str) or not re.fullmatch(r"sha256:[0-9a-f]{64}",image):
        raise ValueError("invalid pinned image")
    h=c["HostConfig"]
    cfg=c["Config"]
    if (c["Name"]!="/dsig-prod-candidate-candidate-1" or c["Image"]!=image
        or c["State"]["Status"]!="exited" or c["State"]["OOMKilled"] is not False
        or cfg["Labels"].get("com.docker.compose.project")!="dsig-prod-candidate"
        or cfg["Labels"].get("com.docker.compose.service")!="candidate"
        or cfg["User"]!="10001:10001" or h["Privileged"] is not False
        or h["ReadonlyRootfs"] is not True or h["RestartPolicy"]["Name"]!="no"
        or "ALL" not in h["CapDrop"] or "no-new-privileges:true" not in h["SecurityOpt"]
        or h["NetworkMode"]!="dsig-prod-candidate_default"
        or h["PortBindings"]!={"8080/tcp":[{"HostIp":"127.0.0.1","HostPort":"8310"}]}):
        raise ValueError("candidate runtime mismatch")
    mounts=c["Mounts"]
    if len(mounts)!=2:
        raise ValueError("unexpected mounts")
    by_dest={m["Destination"]:m for m in mounts}
    data=by_dest["/app/data"]
    av=by_dest["/run/dsig-clamav"]
    if (data["Type"]!="volume" or data["Name"]!="dsig-prod-candidate_candidate-data"
        or data["Source"]!="/var/lib/docker/volumes/dsig-prod-candidate_candidate-data/_data"
        or data["RW"] is not True or av["Type"]!="bind" or av["Source"]!="/run/clamav"
        or av["RW"] is not False):
        raise ValueError("unexpected candidate mounts")
    env=cfg["Env"]
    if [v for v in env if v.startswith("DSIG_ENV=")]!=["DSIG_ENV=REC"]:
        raise ValueError("candidate environment mismatch")
    return {"status":"REVIEW_REQUIRED","qualification_only":True,"startup_authorized":False,"production_authorized":False}
