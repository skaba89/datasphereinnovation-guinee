"""Offline DSIG receivables handoff; not a Kora API or statutory invoice."""
import hashlib
import json
import hmac
import re
import uuid
from decimal import Decimal
from datetime import date
import credit_notes

def export_receivables(db):
    rows=[]
    for ident, reference, currency, amount, due in db.execute("""SELECT i.id,i.reference,q.currency,i.amount,i.due_date
        FROM invoices i JOIN missions m ON m.id=i.mission_id JOIN quotes q ON q.id=m.quote_id
        ORDER BY i.id"""):
        if currency not in ("GNF","XOF","EUR","USD"):
            raise ValueError("unsupported currency")
        value=Decimal(amount)
        if not value.is_finite() or value<=0 or date.fromisoformat(due).isoformat()!=due:
            raise ValueError("invalid receivable")
        # The balance rule lives in credit_notes only; what is neither credited nor due has been paid.
        credit,balance=credit_notes.credited(db,ident),credit_notes.balance(db,ident,amount)
        paid=value-credit-balance
        if not paid.is_finite() or not credit.is_finite() or paid<0 or credit<0 or balance<0:
            raise ValueError("invalid balance")
        rows.append(dict(source_id=ident,reference=reference,currency=currency,
                         amount=str(value),paid=str(paid),credited=str(credit),balance=str(balance),due_date=due))
    report=dict(schema_version=2,source="DSIG",destination="KORA_PROPOSED",items=rows,
                statutory_invoice=False,transfer_executed=False,import_authorized=False)
    report["sha256"]=hashlib.sha256(json.dumps(report,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    verify_export(report)
    return report

def verify_export(report):
    """Validate the proposed handoff locally; a digest is not a signature."""
    expected={"schema_version":2,"source":"DSIG","destination":"KORA_PROPOSED",
              "statutory_invoice":False,"transfer_executed":False,"import_authorized":False}
    if not isinstance(report,dict) or set(report)!=set(expected)|{"items","sha256"}:
        raise ValueError("invalid envelope")
    if any(type(report[k]) is not type(v) or report[k]!=v for k,v in expected.items()):
        raise ValueError("invalid envelope")
    rows=report["items"]
    if not isinstance(rows,list) or len(rows)>100000:
        raise ValueError("invalid items")
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"source_id","reference","currency","amount","paid","credited","balance","due_date"} or any(not isinstance(v,str) for v in row.values()):
            raise ValueError("invalid row")
        ident=row["source_id"]
        if str(uuid.UUID(ident))!=ident or ident in seen:
            raise ValueError("duplicate or invalid source id")
        seen.add(ident)
        if not 0<len(row["reference"].strip())<=180 or any(ord(c)<32 for c in row["reference"]):
            raise ValueError("invalid reference")
        currency=row["currency"]
        if currency not in ("GNF","XOF","EUR","USD") or date.fromisoformat(row["due_date"]).isoformat()!=row["due_date"]:
            raise ValueError("invalid currency or date")
        values=[]
        for key in ("amount","paid","credited","balance"):
            if not re.fullmatch(r"[0-9]{1,20}(?:\.[0-9]{1,2})?",row[key]):
                raise ValueError("invalid money")
            value=Decimal(row[key])
            if currency in ("GNF","XOF") and value!=value.to_integral_value():
                raise ValueError("fractional local currency")
            values.append(value)
        amount,paid,credit,balance=values
        if amount<=0 or amount!=paid+credit+balance:
            raise ValueError("unbalanced receivable")
    digest=report["sha256"]
    if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
        raise ValueError("invalid digest")
    expected_digest=hashlib.sha256(json.dumps({k:v for k,v in report.items() if k!="sha256"},sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if not hmac.compare_digest(digest,expected_digest):
        raise ValueError("digest mismatch")
    return dict(status="REVIEW_REQUIRED",items=len(rows),digest_valid=True,provenance_authenticated=False,import_authorized=False,transfer_executed=False)
