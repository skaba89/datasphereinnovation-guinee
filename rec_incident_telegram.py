"""Format existing incident outbox events for Telegram; no automatic sending."""
import json
import re
from rec_telegram_transport import send

CHECKS=frozenset(("container_healthy","api_health","api_ready",
                  "antivirus_clean_scan","backup_recent","disk_available"))
KINDS=frozenset(("OPEN","CHANGED","REMINDER","RECOVERED"))

def message(event):
    if not isinstance(event,(list,tuple)) or len(event)!=4:
        raise ValueError("invalid incident event")
    ident,kind,raw,observed=event
    if (not isinstance(ident,str) or not re.fullmatch(r"[a-f0-9]{32}",ident)
        or not isinstance(kind,str) or kind not in KINDS
        or type(observed) is not int or observed<0
        or not isinstance(raw,str) or len(raw)>1024):
        raise ValueError("invalid incident event")
    failed=json.loads(raw)
    if (not isinstance(failed,list) or any(not isinstance(k,str) for k in failed)
        or failed!=sorted(set(failed)) or not set(failed)<=CHECKS
        or (kind=="RECOVERED")!= (not failed)):
        raise ValueError("invalid failed checks")
    return "DSIG REC: "+kind+" | "+ident+" | UTC epoch "+str(observed)+" | "+(", ".join(failed) or "all checks healthy")

def deliver(event,token,chat_id,*,transport=send):
    # Existing outbox transport contract: exceptions trigger retry, not ACK.
    if transport(token,chat_id,message(event)) is not True:
        raise ValueError("Telegram did not accept incident")
