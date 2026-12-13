"""Trace a qualified intake through the existing CRM, estimates and missions."""
import uuid
import crm
import accounts
import lead_automation


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS request_opportunities (
        request_id TEXT PRIMARY KEY REFERENCES requests(id),
        opportunity_id TEXT NOT NULL UNIQUE REFERENCES opportunities(id),
        actor TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    # Requests attached to an opportunity born from another request: several may share the same one.
    db.execute("""CREATE TABLE IF NOT EXISTS request_attachments (
        request_id TEXT PRIMARY KEY REFERENCES requests(id),
        opportunity_id TEXT NOT NULL REFERENCES opportunities(id),
        actor TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")


def read(db, rid):
    row = db.execute("""SELECT l.opportunity_id,o.title,o.status,
        (SELECT count(*) FROM quotes q WHERE q.opportunity_id=o.id),
        (SELECT count(*) FROM missions m WHERE m.opportunity_id=o.id)
        FROM (SELECT request_id,opportunity_id FROM request_opportunities
              UNION ALL SELECT request_id,opportunity_id FROM request_attachments) l
        JOIN opportunities o ON o.id=l.opportunity_id
        WHERE l.request_id=?""",(rid,)).fetchone()
    return dict(zip(('opportunity_id','title','status','quotes','missions'),row)) if row else None


def name_key(name):
    return ' '.join(name.casefold().split())


def plan(db, rid):
    """What a conversion will do; the administration page shows it before the click.

    CREER: new opportunity. QUALIFIER: the linked prospect becomes qualified. RATTACHER: link only, status kept.
    The opportunity created by the request itself is reused unless it was lost. One found by e-mail address only
    is reused while open and for the same organisation: one address can serve two companies.
    """
    lead=lead_automation.read(db,rid)
    if not lead or lead['status']=='PERDU':
        return {'action':'CREER','opportunity_id':''}
    if lead['outcome']=='DUPLICATE':
        if lead['status'] not in lead_automation.OPEN:
            return {'action':'CREER','opportunity_id':''}
        wanted=name_key(db.execute('SELECT org FROM requests WHERE id=?',(rid,)).fetchone()[0])
        company,linked=db.execute("""SELECT o.company,g.name_key FROM opportunities o
            LEFT JOIN organization_links l ON l.opportunity_id=o.id
            LEFT JOIN organizations g ON g.id=l.organization_id WHERE o.id=?""",(lead['opportunity_id'],)).fetchone()
        if wanted!=(linked or name_key(company)):
            return {'action':'CREER','opportunity_id':'','other_organization':True}
    return {'action':'QUALIFIER' if lead['status']=='PROSPECT' else 'RATTACHER','opportunity_id':lead['opportunity_id']}


def convert(db, rid, actor):
    existing = read(db,rid)
    if existing:
        return existing, False
    row=db.execute("SELECT nom,org,email,besoin,solution,status FROM requests WHERE id=?",(rid,)).fetchone()
    if not row:
        raise LookupError()
    name,company,email,need,solution,status=row
    if status!='QUALIFIEE' or need=='Candidature spontanée':
        raise ValueError()
    chosen=plan(db,rid)
    oid=chosen['opportunity_id']
    if chosen['action']=='QUALIFIER':
        # Promote the linked prospect instead of creating a second opportunity. A next step written by hand is kept.
        version,step=db.execute("SELECT version,next_action FROM opportunities WHERE id=?",(oid,)).fetchone()
        if step in ('',lead_automation.NEXT_ACTION):
            step='Prendre contact et cadrer le besoin'
        db.execute("UPDATE opportunities SET status='QUALIFIE',next_action=?,version=? WHERE id=?",(step,version+1,oid))
        db.execute("INSERT INTO opportunity_events(opportunity_id,status,version) VALUES (?,?,?)",(oid,'QUALIFIE',version+1))
    elif chosen['action']=='CREER':
        values=crm.validate(dict(company=company,contact=name,email=email,
            title=lead_automation.title(need,solution),mode=lead_automation.mode(need),
            skills='',consultant_id='',next_action='Prendre contact et cadrer le besoin',
            followup='',notes='Demande source : '+rid,status='QUALIFIE'))
        oid=str(uuid.uuid4())
        db.execute("INSERT INTO opportunities(id,"+",".join(values)+") VALUES("+",".join("?" for _ in range(len(values)+1))+")",(oid,*values.values()))
        db.execute("INSERT INTO opportunity_events(opportunity_id,status,version) VALUES (?,?,1)",(oid,'QUALIFIE'))
    if not db.execute("SELECT 1 FROM organization_links WHERE opportunity_id=?",(oid,)).fetchone():
        link_organization(db,oid,db.execute('SELECT company FROM opportunities WHERE id=?',(oid,)).fetchone()[0])
    origin=lead_automation.read(db,rid) if chosen['opportunity_id'] else None
    table='request_attachments' if origin and origin['outcome']=='DUPLICATE' else 'request_opportunities'
    db.execute(f"INSERT INTO {table}(request_id,opportunity_id,actor) VALUES (?,?,?)",(rid,oid,actor))
    accounts.event(db,actor,'DEMANDE_CONVERTIE',rid)
    return read(db,rid), True


def link_organization(db, oid, company):
    # Reuse exact normalized organization names; never overwrite existing records.
    key=name_key(company)
    org=db.execute('SELECT id FROM organizations WHERE name_key=?',(key,)).fetchone()
    if org:
        org_id=org[0]
    else:
        org_id=str(uuid.uuid4())
        db.execute("INSERT INTO organizations(id,name,name_key,kind,country,notes) VALUES (?,?,?,'PROSPECT','','')",(org_id,company,key))
    db.execute("INSERT INTO organization_links VALUES (?,?)",(oid,org_id))


def handle(h,connect,rid):
    if not h.admin_authorized():
        return
    if h.role not in ('ADMIN','COMMERCIAL'):
        return h.json_response(403,{'error':'Permission insuffisante.'})
    try:
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            result,created=convert(db,rid,h.actor)
    except LookupError:
        return h.json_response(404,{'error':'Demande introuvable.'})
    except ValueError:
        return h.json_response(409,{'error':'Seule une demande commerciale qualifiée peut être convertie.'})
    return h.json_response(201 if created else 200,result)
