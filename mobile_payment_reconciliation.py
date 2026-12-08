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
    balance=Decimal(receivable["balance"])
    if not balance.is_finite() or balance<0:
        raise ValueError("invalid balance")
    matches=(currency==receivable["currency"] and candidate["invoice_reference"]==receivable["reference"] and amount<=balance)
    return dict(status="REVIEW_REQUIRED" if matches else "UNMATCHED",
                provider_verified=False,payment_recorded=False,transfer_executed=False)
