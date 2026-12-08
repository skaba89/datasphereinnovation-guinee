"""Offline DSIG receivables handoff; not a Kora API or statutory invoice."""
import hashlib
import json
from decimal import Decimal
from datetime import date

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
        paid=sum((Decimal(r[0]) for r in db.execute("SELECT amount FROM payments WHERE invoice_id=?",(ident,))),Decimal(0))
        if not paid.is_finite() or not 0<=paid<=value:
            raise ValueError("invalid balance")
        rows.append(dict(source_id=ident,reference=reference,currency=currency,
                         amount=str(value),paid=str(paid),balance=str(value-paid),due_date=due))
    report=dict(schema_version=1,source="DSIG",destination="KORA_PROPOSED",items=rows,
                statutory_invoice=False,transfer_executed=False,import_authorized=False)
    report["sha256"]=hashlib.sha256(json.dumps(report,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return report
