"""Read-only aggregate counts from the isolated public contact database."""
def snapshot(db):
    rows=db.execute("SELECT status,language,count(*) FROM contact_requests WHERE erased_at IS NULL GROUP BY status,language").fetchall()
    return {"received_not_erased":sum(r[2] for r in rows),"by_status_language":[{"status":s,"language":l,"count":n} for s,l,n in sorted(rows)],"crm_transfer_verified":False,"visitor_conversion_measured":False}
