"""Deterministic tender preparation aid; no LLM, external transfer or submission."""
from datetime import date

def prepare_brief(tender, *, today):
    if type(today) is not date or not isinstance(tender, dict):
        raise ValueError("invalid input")
    required=("title","client","deadline","reference","owner","budget","currency","stage")
    if any(not isinstance(tender.get(key),str) for key in required):
        raise ValueError("invalid tender fields")
    deadline=date.fromisoformat(tender["deadline"])
    if deadline.isoformat()!=tender["deadline"]:
        raise ValueError("invalid deadline")
    days=(deadline-today).days
    missing=[key for key in ("reference","owner","budget") if not tender[key].strip()]
    return {"scope":"local_rule_based_assistance","title":tender["title"],"client":tender["client"],
            "days_remaining":days,"missing_fields":missing,
            "attention":"EXPIRED" if days<0 else "URGENT" if days<=7 else "REVIEW",
            "checklist":["Verify eligibility and official tender documents",
                         "Confirm budget and currency","Assign a responsible reviewer",
                         "Review technical and financial proposals","Obtain human submission approval"],
            "ai_generated":False,"submission_authorized":False,"external_transfer":False}
