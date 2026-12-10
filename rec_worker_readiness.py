"""Readiness decision for REC workers; does not execute or send jobs."""
import re

def evaluate(container, expected_id, expected_image, ready):
    if (not isinstance(expected_id,str) or not re.fullmatch(r"[a-f0-9]{64}",expected_id)
        or not isinstance(expected_image,str) or not re.fullmatch(r"sha256:[a-f0-9]{64}",expected_image)):
        raise ValueError("pinned identity required")
    if not isinstance(container,dict):
        raise ValueError("invalid container")
    cfg=container.get("Config",{})
    labels=cfg.get("Labels") or {}
    if (container.get("Id")!=expected_id or container.get("Image")!=expected_image
        or container.get("Name")!="/dsig-rec-dsig-1"
        or labels.get("com.docker.compose.project")!="dsig-rec"
        or labels.get("com.docker.compose.service")!="dsig"
        or [v for v in cfg.get("Env",[]) if v.startswith("DSIG_ENV=")]!=["DSIG_ENV=REC"]):
        raise ValueError("REC identity mismatch")
    state=container.get("State",{})
    healthy=(state.get("Running") is True and state.get("Status")=="running"
             and state.get("OOMKilled") is False
             and state.get("Health",{}).get("Status")=="healthy"
             and ready is True)
    return dict(status="READY" if healthy else "DEFERRED",worker_execution_authorized=False,
                notification_sent=False,production_authorized=False)
