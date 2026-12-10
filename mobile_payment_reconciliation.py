"""Offline matching of verified-by-operator payment candidates. Never books money."""
from decimal import Decimal
import re

def match_candidate(candidate, receivable):
    required={"provider","reference","currency","amount","invoice_reference"}
    if not isinstance(candidate,dict) or set(candidate)!=required or any(not isinstance(v,str) for v in candidate.values()):
        raise ValueError("invalid candidate")
    if candidate["provider"] not in ("ORANGE_MONEY","MTN_MOMO","OTHER"):
        raise ValueError("invalid provider")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}",candidate["reference"]):
        raise ValueError("invalid reference")
    currency=candidate["currency"]
    if currency not in ("GNF","XOF","EUR","USD") or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?",candidate["amount"]):
        raise ValueError("invalid amount")
    amount=Decimal(candidate["amount"])
    if amount<=0 or (currency in ("GNF","XOF") and amount!=amount.to_integral_value()):
        raise ValueError("invalid amount")
    if not isinstance(candidate["invoice_reference"],str) or not 0<len(candidate["invoice_reference"].strip())<=180 or any(ord(c)<32 for c in candidate["invoice_reference"]):
        raise ValueError("invalid invoice reference")
    balance=Decimal(receivable["balance"])
    if not balance.is_finite() or balance<0:
        raise ValueError("invalid balance")
    matches=(currency==receivable["currency"] and candidate["invoice_reference"]==receivable["reference"] and amount<=balance)
    return dict(status="REVIEW_REQUIRED" if matches else "UNMATCHED",
                provider_verified=False,payment_recorded=False,transfer_executed=False)

def reconcile_batch(candidates, receivables):
    """Review candidates without mutating balances or recording payments."""
    if not isinstance(candidates,list) or not isinstance(receivables,list) or len(candidates)>10000 or len(receivables)>10000:
        raise ValueError("invalid batch")
    index={}
    for row in receivables:
        if not isinstance(row,dict) or not all(isinstance(row.get(k),str) for k in ("currency","reference","balance")):
            raise ValueError("invalid receivable")
        key=(row["currency"],row["reference"])
        if key in index:
            raise ValueError("ambiguous invoice reference")
        if row["currency"] not in ("GNF","XOF","EUR","USD") or not re.fullmatch(r"[0-9]{1,20}(?:\.[0-9]{1,2})?",row["balance"]):
            raise ValueError("invalid balance")
        if not 0<len(row["reference"].strip())<=180 or any(ord(c)<32 for c in row["reference"]):
            raise ValueError("invalid invoice reference")
        if row["currency"] in ("GNF","XOF") and Decimal(row["balance"])!=Decimal(row["balance"]).to_integral_value():
            raise ValueError("fractional local currency balance")
        index[key]=dict(row)
    seen=set()
    identities={}
    for candidate in candidates:
        if not isinstance(candidate,dict) or not all(isinstance(candidate.get(k),str) for k in ("provider","reference")):
            raise ValueError("invalid candidate identity")
        identity=(candidate["provider"],candidate["reference"])
        if identity in identities and identities[identity]!=candidate:
            raise ValueError("conflicting duplicate payment")
        identities[identity]=candidate
    results=[]
    for candidate in candidates:
        if not isinstance(candidate,dict):
            raise ValueError("invalid candidate")
        key=(candidate.get("currency"),candidate.get("invoice_reference"))
        # Validate even when no matching invoice exists.
        placeholder=dict(currency=candidate.get("currency"),reference="",balance="0")
        row=index.get(key,placeholder) if all(isinstance(x,str) for x in key) else placeholder
        result=match_candidate(candidate,row)
        identity=(candidate["provider"],candidate["reference"])
        if identity in seen:
            result["status"]="DUPLICATE"
        elif result["status"]=="REVIEW_REQUIRED":
            row["balance"]=str(Decimal(row["balance"])-Decimal(candidate["amount"]))
        seen.add(identity)
        results.append(dict(provider=identity[0],reference=identity[1],**result))
    return dict(items=results,provider_verified=False,payment_recorded=False,transfer_executed=False)
