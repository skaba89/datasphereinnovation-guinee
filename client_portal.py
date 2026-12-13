"""Client-only read projections and support intake, scoped by the session's organization."""
import json
import text_search
import sqlite3
import time
from datetime import date
from decimal import Decimal
from urllib.parse import parse_qs,urlsplit
import accounts
import credit_notes
import crm
import document_publications
import documents
import support


KINDS=('contracts','subscriptions','invoices','tickets','documents','access')


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS client_accounts(
        account_id TEXT PRIMARY KEY REFERENCES accounts(id),
        organization_id TEXT NOT NULL REFERENCES organizations(id))""")
    db.execute('CREATE INDEX IF NOT EXISTS client_accounts_org ON client_accounts(organization_id)')
    db.execute("""CREATE TABLE IF NOT EXISTS client_portal_tickets(
        ticket_id TEXT PRIMARY KEY REFERENCES customer_tickets(id),
        account_id TEXT NOT NULL REFERENCES accounts(id),
        request_text TEXT NOT NULL)""")
    # Single replies written before the conversation existed (V334): read only. customer_tickets.resolution never leaves the CRM.
    db.execute("""CREATE TABLE IF NOT EXISTS client_ticket_replies(
        ticket_id TEXT PRIMARY KEY REFERENCES client_portal_tickets(ticket_id),
        reply TEXT NOT NULL, actor TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    support.schema(db)


def records(db,org,kind):
    if kind not in KINDS:
        raise ValueError('invalid projection')
    if kind=='documents':
        # Contract classification alone is not consent to publish, even metadata.
        return document_publications.visible(db,org)
    if kind=='access':
        # V333: who may open this space. Changes are asked through support and made by an administrator.
        return [dict(name=name,state='SUSPENDU' if not enabled else 'ACTIF' if ready else 'A_ACTIVER')
                for name,enabled,ready in db.execute("""SELECT a.username,a.enabled,
                    EXISTS(SELECT 1 FROM credentials k WHERE k.account_id=a.id) AND EXISTS(SELECT 1 FROM mfa m WHERE m.account_id=a.id AND m.enabled=1)
                    FROM client_accounts c JOIN accounts a ON a.id=c.account_id AND a.role='CLIENT'
                    WHERE c.organization_id=? AND NOT EXISTS(SELECT 1 FROM archived_accounts x WHERE x.account_id=a.id) ORDER BY a.username""",(org,))]
    if kind=='contracts':
        return [dict(r) for r in db.execute("""SELECT m.contract_ref AS reference,q.title,m.start_date,m.end_date,m.status
            FROM missions m JOIN quotes q ON q.id=m.quote_id AND q.opportunity_id=m.opportunity_id
            JOIN organization_links l ON l.opportunity_id=m.opportunity_id
            WHERE l.organization_id=? ORDER BY m.start_date DESC,m.id""",(org,))]
    if kind=='subscriptions':
        rows=[]
        today=date.today().isoformat()
        for r in db.execute("""SELECT s.id,s.reference,f.title,s.starts_on,s.ends_on
            FROM saas_subscriptions s JOIN saas_offers f ON f.id=s.offer_id
            JOIN organization_links l ON l.opportunity_id=f.opportunity_id
            WHERE l.organization_id=? ORDER BY s.starts_on DESC,s.id""",(org,)):
            item=dict(r);sid=item.pop('id')
            item['status']=crm.subscription_status(item['starts_on'],item['ends_on'],today)
            lifecycle=crm.subscription_lifecycle(db,sid,item['starts_on'],item['ends_on'],today,'CLIENT')
            item['lifecycle']=lifecycle['state'];rows.append(item)
        return rows
    if kind=='invoices':
        rows=[]
        for r in db.execute("""SELECT i.id,i.reference,q.title,q.currency,i.amount,i.due_date
            FROM invoices i JOIN missions m ON m.id=i.mission_id
            JOIN quotes q ON q.id=m.quote_id AND q.opportunity_id=m.opportunity_id
            JOIN organization_links l ON l.opportunity_id=m.opportunity_id
            WHERE l.organization_id=? ORDER BY i.due_date DESC,i.id""",(org,)):
            item=dict(r);iid=item.pop('id')
            item['kind']='PRESTATION'
            item['payments']=[dict(p) for p in db.execute('SELECT reference,amount,paid_date AS paid_on FROM payment_movements WHERE invoice_id=? ORDER BY paid_date,id',(iid,))]
            item['credits']=[{k:c[k] for k in ('reference','amount','issued_on')} for c in credit_notes.listed(db,iid)]
            rows.append(item)
        for r in db.execute("""SELECT i.id,i.reference,f.title,p.currency,p.recurring,p.one_off,i.tax,i.due_on AS due_date
            FROM saas_invoice_register i JOIN saas_billing_preparations p ON p.subscription_id=i.subscription_id AND p.period_start=i.period_start
            JOIN saas_subscriptions s ON s.id=i.subscription_id JOIN saas_offers f ON f.id=s.offer_id
            JOIN organization_links l ON l.opportunity_id=f.opportunity_id
            WHERE l.organization_id=? ORDER BY i.due_on DESC,i.id""",(org,)):
            item=dict(r);iid=item.pop('id')
            item['amount']=str(sum((Decimal(item.pop(k)) for k in ('recurring','one_off','tax')),Decimal(0)))
            item['kind']='SAAS'
            item['payments']=[dict(p) for p in db.execute('SELECT reference,amount,paid_on FROM saas_receipt_movements WHERE invoice_id=? ORDER BY paid_on,id',(iid,))]
            rows.append(item)
        for item in rows:
            paid=sum((Decimal(p['amount']) for p in item['payments']),Decimal(0))
            credit=sum((Decimal(c['amount']) for c in item.setdefault('credits',[])),Decimal(0))
            item.update(paid=str(paid),credited=str(credit),balance=str(Decimal(item['amount'])-paid-credit))
        return sorted(rows,key=lambda x:(x['due_date'],x['reference'],x['kind']),reverse=True)
    return [dict(r) for r in db.execute("""SELECT t.id,t.title,t.status,t.opened_on,t.closed_on,p.request_text,
        coalesce((SELECT m.body FROM support_messages m WHERE m.ticket_id=t.id AND m.side='EQUIPE' ORDER BY m.id DESC LIMIT 1),r.reply,'') AS reply
        FROM customer_tickets t JOIN client_portal_tickets p ON p.ticket_id=t.id LEFT JOIN client_ticket_replies r ON r.ticket_id=t.id
        WHERE t.organization_id=? ORDER BY t.opened_on DESC,t.id""",(org,))]


def bound_organization(db,h):
    """Recheck binding, current session and MFA inside the same transaction as access."""
    return db.execute("""SELECT o.id,o.name FROM client_accounts c JOIN organizations o ON o.id=c.organization_id
        JOIN accounts a ON a.id=c.account_id JOIN mfa m ON m.account_id=a.id AND m.enabled=1
        JOIN credentials k ON k.account_id=a.id JOIN sessions s ON s.account_id=a.id
        WHERE a.id=? AND a.enabled=1 AND a.role='CLIENT' AND o.kind='CLIENT'
        AND s.token_hash=? AND s.expires>?""",(h.actor_id,accounts.digest(accounts.session_cookie(h)),int(time.time()))).fetchone()


def download(h,connect):
    """One published version. Unknown, unpublished, revoked and foreign documents get the same answer."""
    if not h.admin_authorized():return
    if h.role!='CLIENT' or h.headers.get('Authorization')!='Bearer session':
        return h.json_response(403,{'error':'Session client nominative requise.'})
    ident=h.path.rsplit('/',1)[1]
    with connect() as db:
        db.row_factory=sqlite3.Row
        db.execute('BEGIN')
        org=bound_organization(db,h)
        if not org:return h.json_response(403,{'error':'Rattachement client ou session invalide.'})
        row=document_publications.readable(db,org['id'],ident)
    if not row:return h.json_response(404,{'error':'Document introuvable.'})
    return documents.send(h,connect,row,'DOCUMENT_TELECHARGE_CLIENT')


def ticket(h,connect,ident,action=None):
    """One request of the client's organisation: its conversation, or one action on it."""
    if not h.admin_authorized():return
    if h.role!='CLIENT' or h.headers.get('Authorization')!='Bearer session':
        return h.json_response(403,{'error':'Session client nominative requise.'})
    data=None
    if action:
        try:data=support.body_of(h)
        except (ValueError,TypeError):pass
    try:
        with connect() as db:
            db.row_factory=sqlite3.Row
            db.execute('BEGIN IMMEDIATE' if action else 'BEGIN')
            org=bound_organization(db,h)
            if not org:return h.json_response(403,{'error':'Rattachement client ou session invalide.'})
            if action:support.portal_act(db,org['id'],ident,action,data,h.actor,h.actor_id);result={'id':ident}
            else:result=support.portal_thread(db,org['id'],ident)
        return h.json_response(201 if action=='messages' else 200,result)
    except support.Refused as refused:return h.json_response(refused.status,{'error':refused.message})
    except (ValueError,TypeError,KeyError):return h.json_response(400,{'error':'Champs invalides.'})


def handle(h,connect,method):
    if not h.admin_authorized():return
    if h.role!='CLIENT' or h.headers.get('Authorization')!='Bearer session':
        return h.json_response(403,{'error':'Session client nominative requise.'})
    try:
        if method not in ('GET','POST'):raise ValueError()
        query=parse_qs(urlsplit(h.path).query,keep_blank_values=True)
        if set(query)-{'kind','page','q'} or any(len(v)!=1 for v in query.values()):raise ValueError()
        if method=='POST' and query:raise ValueError()
        kind=query.get('kind',['contracts'])[0];page=int(query.get('page',['1'])[0]);q=text_search.fold(query.get('q',[''])[0])
        if kind not in KINDS or not 1<=page<=10000 or len(q)>120:raise ValueError()
        if method=='POST':
            size=int(h.headers.get('Content-Length','0'))
            if not 0<size<=8000 or h.headers.get_content_type()!='application/json':raise ValueError()
            data=json.loads(h.rfile.read(size))
            if not isinstance(data,dict) or set(data)-{'category'}!={'title','description'} or data.get('category','AUTRE') not in support.CATEGORIES:raise ValueError()
            for key,limit in (('title',180),('description',2000)):
                if not isinstance(data[key],str) or not data[key].strip() or len(data[key])>limit or '\x00' in data[key]:raise ValueError()
    except (ValueError,TypeError,UnicodeError):return h.json_response(400,{'error':'Champs invalides.'})
    with connect() as db:
        db.row_factory=sqlite3.Row
        db.execute('BEGIN IMMEDIATE' if method=='POST' else 'BEGIN')
        org=bound_organization(db,h)
        if not org:return h.json_response(403,{'error':'Rattachement client ou session invalide.'})
        if method=='GET':
            items=[r for r in records(db,org['id'],kind) if q in text_search.fold(' '.join(str(v) for v in r.values()))]
            result={'organization':org['name'],'items':items[(page-1)*10:page*10],'total':len(items),'page':page}
            if kind=='invoices':
                totals={}
                for item in items:
                    values=totals.setdefault(item['currency'],dict(amount=Decimal(0),credited=Decimal(0),paid=Decimal(0),balance=Decimal(0)))
                    for key in values:values[key]+=Decimal(item[key])
                result['invoice_totals']={currency:{key:str(value) for key,value in values.items()} for currency,values in sorted(totals.items())}
            return h.json_response(200,result)
        # Staff see the request on the support page and in the alerts; no external notification.
        ident=support.create(db,org['id'],data['title'].strip(),'NORMALE',h.actor,side='CLIENT',category=data.get('category','AUTRE'),request=(h.actor_id,data['description'].strip()))
        db.commit()
        return h.json_response(201,{'id':ident})
