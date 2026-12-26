"""Local-only DSIG request intake; no mail or external integrations."""
import argparse
import text_search
import csv
import hmac
import json
import os
import re
import sqlite3
import sys
import time
import uuid
from contextlib import closing
import tenders
import tender_requirements
import consultants
import recruitment
import appointments
import crm_tasks
import crm_emails
import crm
import saas_changes
import organizations
import price_grid
import quotes
import quote_pdf
import direction
import missions
import contracts
import billing
import treasury
import reporting
import reconciliation
import payment_corrections
import kora_handoff
import mobile_payments
import client_portal
import support
import documents
import document_publications
import alerts
import notifications
import contact_mail
import request_workflow
import request_triage
import request_conversion
import lead_automation
import lead_scoring
import acquisition_cockpit
import client_overview
import global_search
import weekly_report
import quote_followups
import retention
import billing_automation
import contact_delivery
import accounts
import own_activity
import authentication
import operations
from collections import defaultdict
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, BoundedSemaphore
from urllib.parse import urlsplit, parse_qs, unquote

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("DSIG_DB", ROOT / "data" / "requests.sqlite3"))
from contact_form import NEEDS, SIZES, OPTIONAL, PHONE, validate  # single source (REC + PROD contact service)
RATE = defaultdict(list)
RATE_LOCK = Lock()
STATUSES = ("NOUVELLE", "QUALIFIEE", "EN_COURS", "GAGNEE", "PERDUE")
ADMIN_TOKEN = os.environ.get("DSIG_ADMIN_TOKEN", "")


def configured_origin():
    """An explicit HTTPS origin, never derived from forwarded headers."""
    origin = os.environ.get('DSIG_HTTPS_ORIGIN', '')
    if origin and not re.fullmatch(r'https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', origin):
        raise ValueError('DSIG_HTTPS_ORIGIN must be an exact HTTPS hostname')
    return origin


# Database file -> (device, inode, SQLite schema version) last left complete by this process.
SCHEMA_READY = {}


def schema_state(db, target):
    """Changes when the file is replaced or restored, and when any process alters a table or index."""
    info = os.stat(target)
    return info.st_dev, info.st_ino, db.execute('PRAGMA schema_version').fetchone()[0]


def connect(path=None):
    target = DB if path is None else Path(path)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(target, timeout=10)
    try:
        db.execute('PRAGMA synchronous=FULL')  # a confirmed write survives a power cut, in both journal modes
        os.chmod(target, 0o600)
        key = os.path.abspath(target)
        if SCHEMA_READY.get(key) != schema_state(db, target):
            ensure_schema(db)
            SCHEMA_READY[key] = schema_state(db, target)
    except BaseException:
        db.close()
        raise
    return db


def apply_journal_mode(path=None):
    """Set the journal mode once at start-up: it is stored in the database file, so every later connection shares it.

    WAL is opt-in (DSIG_SQLITE_WAL=1); removing the variable and restarting folds the log back into one file.
    A database held by another process keeps its current mode, which stays safe, and the gap is logged.
    """
    wanted = 'wal' if os.environ.get('DSIG_SQLITE_WAL') == '1' else 'delete'
    with closing(connect(path)) as db:
        current = db.execute('PRAGMA journal_mode').fetchone()[0]
        if current != wanted:
            try:
                current = db.execute('PRAGMA journal_mode=' + wanted).fetchone()[0]
            except sqlite3.OperationalError:
                pass
            log_event('journal_mode', wanted=wanted, current=current)
    return current


def ensure_schema(db):
    """Create or complete every table and index. Costly: connect() runs it once per database state."""
    db.execute("""CREATE TABLE IF NOT EXISTS requests (
        id TEXT PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        nom TEXT NOT NULL, org TEXT NOT NULL, email TEXT NOT NULL,
        besoin TEXT NOT NULL, solution TEXT NOT NULL, message TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'NOUVELLE')""")
    # V174: optional phone / WhatsApp (additive column; older images ignore it).
    if 'telephone' not in {row[1] for row in db.execute('PRAGMA table_info(requests)')}:
        with db:
            # Another connection may have migrated since the check: look again under the write lock.
            db.execute('BEGIN IMMEDIATE')
            if 'telephone' not in {row[1] for row in db.execute('PRAGMA table_info(requests)')}:
                db.execute("ALTER TABLE requests ADD COLUMN telephone TEXT NOT NULL DEFAULT ''")
    # V390: language of the visitor (fr/en), so the commercial answers in it (additive column; older images ignore it).
    if 'language' not in {row[1] for row in db.execute('PRAGMA table_info(requests)')}:
        with db:
            db.execute('BEGIN IMMEDIATE')
            if 'language' not in {row[1] for row in db.execute('PRAGMA table_info(requests)')}:
                db.execute("ALTER TABLE requests ADD COLUMN language TEXT NOT NULL DEFAULT 'fr'")
    db.execute("""CREATE TABLE IF NOT EXISTS request_events (
        id INTEGER PRIMARY KEY, request_id TEXT NOT NULL REFERENCES requests(id),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        previous_status TEXT NOT NULL, new_status TEXT NOT NULL)""")
    tenders.schema(db)
    tender_requirements.schema(db)
    consultants.schema(db)
    recruitment.schema(db)
    appointments.schema(db)
    crm_tasks.schema(db)
    crm_emails.schema(db)
    crm.schema(db)
    organizations.schema(db)
    quotes.schema(db)
    price_grid.schema(db)
    missions.schema(db)
    contracts.schema(db)
    billing.schema(db)
    treasury.schema(db)
    reconciliation.schema(db)
    kora_handoff.schema(db)
    mobile_payments.schema(db)
    client_portal.schema(db)
    accounts.schema(db)
    documents.schema(db)
    document_publications.schema(db)
    notifications.schema(db)
    contact_mail.schema(db)
    request_workflow.schema(db)
    request_triage.schema(db)
    request_conversion.schema(db)
    lead_automation.schema(db)
    billing_automation.schema(db)
    # Schema setup may seed rows (e.g. default email templates): commit it so callers start
    # outside any transaction and can open their own (BEGIN IMMEDIATE).
    if db.in_transaction:
        db.commit()


def guarded(method):
    """Unstorable input or an unavailable database gets an explicit refusal, not a dropped connection."""
    def run(self):
        try:
            return method(self)
        except (UnicodeError, OverflowError, RecursionError):
            status, message = 400, 'Champs invalides.'
        except sqlite3.OperationalError:
            status, message = 503, 'Service momentanément indisponible.'
        self.close_connection = True
        if not self.response_started:
            self.json_response(status, {'error': message})
    return run


METHODS = ('GET', 'HEAD', 'POST', 'PATCH', 'PUT', 'DELETE', 'OPTIONS')


def log_event(event, **values):
    """One JSON line per event; callers pass no client-supplied text and no address."""
    sys.stderr.write(json.dumps(dict(event=event, time=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), **values)) + '\n')


class Handler(SimpleHTTPRequestHandler):
    timeout = 10
    response_started = False

    def send_response(self, code, message=None):
        self.response_started = True
        super().send_response(code, message)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "dist"), **kwargs)

    def expected_origin(self):
        return configured_origin() or 'http://' + self.headers.get('Host', '')

    def secure_cookie(self):
        return bool(configured_origin())

    def parse_request(self):
        if not super().parse_request():return False
        lengths=self.headers.get_all('Content-Length',[])
        if self.headers.get('Transfer-Encoding') is not None or len(lengths)>1 or (lengths and not re.fullmatch(r'[0-9]{1,10}',lengths[0])):
            self.send_error(400,'Invalid request framing');return False
        if not self.path.startswith('/') or self.path.startswith('//'):
            self.send_error(400,'Invalid request target');return False
        if len(self.headers.get_all('Host', [])) > 1 or len(self.headers.get_all('Origin', [])) > 1:
            self.send_error(400,'Ambiguous origin or host');return False
        origin = configured_origin()
        if origin and not (self.command == 'GET' and self.path in ('/api/health', '/api/ready')):
            if self.headers.get('Host', '') != origin.removeprefix('https://'):
                self.send_error(403,'Invalid host');return False
        return True

    def log_request(self, code='-', size='-'):
        # Never log query strings or submitted credentials.
        log_event('request', method=self.command if self.command in METHODS else 'OTHER', status=str(int(code)) if isinstance(code, int) else 'unknown')

    def log_error(self, *args):
        # Parser messages quote the request line, hence possibly a token: the status line above is enough.
        pass

    def send_head(self):
        # The site is a flat bundle; refuse unpublished files and symlink escape.
        path=unquote(urlsplit(self.path).path)
        name='index.html' if path=='/' else path[1:]
        # Only the four bundled fonts and their license may use a nested path.
        font_asset=name in {
            'fonts/open-sans-Regular.woff',
            'fonts/open-sans-Semibold.woff',
            'fonts/open-sans-Bold.woff',
            'fonts/open-sans-ExtraBold.woff',
            'fonts/LICENSE.txt',
        }
        if not font_asset and not re.fullmatch(r'[A-Za-z0-9_-]+\.(?:html|css|js|svg|webp|txt|png|webmanifest)',name):
            self.send_error(404);return None
        target=ROOT/'dist'/name
        if (font_asset and target.parent.is_symlink()) or target.is_symlink() or not target.is_file():
            self.send_error(404);return None
        return super().send_head()

    def guess_type(self, path):
        if path.endswith('.woff'):
            return 'font/woff'
        if path.endswith('.webmanifest'):
            return 'application/manifest+json'
        return super().guess_type(path)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(403)

    def json_response(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        if getattr(self,'session_cookie_header',None):self.send_header('Set-Cookie',self.session_cookie_header)
        self.end_headers()
        self.wfile.write(data)

    @guarded
    def do_GET(self):
        if urlsplit(self.path).path=='/api/admin/crm/appointments':return appointments.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/crm/tasks':return crm_tasks.handle(self,connect,'GET')
        if urlsplit(self.path).path in ('/api/admin/crm/email-templates','/api/admin/crm/emails'):return crm_emails.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/recruitment':return recruitment.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/notifications':return notifications.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/alerts':return alerts.handle(self,connect)
        if re.fullmatch(r'/api/admin/documents(?:/[0-9a-f-]{36})?',urlsplit(self.path).path):return documents.handle(self,connect,'GET')
        if re.fullmatch(r'/api/admin/documents/[0-9a-f-]{36}/publication',urlsplit(self.path).path):return document_publications.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/direction/reporting':return reporting.handle(self,connect)
        if urlsplit(self.path).path=='/api/admin/direction/weekly-report':return weekly_report.handle(self,connect)
        if urlsplit(self.path).path=='/api/admin/direction/financial-consolidation':return reporting.consolidation(self,connect)
        if urlsplit(self.path).path in ('/api/admin/billing/reconciliation','/api/admin/direction/reconciliation'):return reconciliation.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/billing/payment-corrections':return payment_corrections.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/billing/kora-batches':return kora_handoff.handle(self,connect,'GET')
        kora_file=re.fullmatch(r'/api/admin/billing/kora-batches/([0-9a-f-]{36})/file',self.path)
        if kora_file:return kora_handoff.handle(self,connect,'GET',kora_file.group(1))
        if urlsplit(self.path).path=='/api/admin/billing/mobile-payments':return mobile_payments.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/direction/saas-monthly':return billing.handle(self,connect,'GET')
        if urlsplit(self.path).path in ('/api/admin/direction/saas-commercial','/api/admin/crm/saas-commercial','/api/admin/crm/saas-renewals','/api/admin/direction/saas-renewals','/api/admin/crm/customer-growth','/api/admin/direction/customer-growth','/api/admin/crm/partners','/api/admin/direction/partners','/api/admin/billing/partner-commissions','/api/admin/direction/partner-commissions','/api/admin/direction/partner-profitability','/api/admin/billing/partner-targets','/api/admin/direction/partner-targets','/api/admin/billing/partner-costs'):return crm.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/billing/expenses':return treasury.handle(self,connect,'GET')
        if re.fullmatch(r'/api/admin/missions/[0-9a-f-]{36}/renewals',urlsplit(self.path).path):return contracts.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/crm/acquisition':return acquisition_cockpit.handle(self,connect)
        if urlsplit(self.path).path=='/api/admin/crm/search':return global_search.handle(self,connect)
        overview_match=re.fullmatch(r'/api/admin/crm/organizations/([0-9a-f-]{36})/overview',urlsplit(self.path).path)
        if overview_match:return client_overview.handle(self,connect,overview_match.group(1))
        if urlsplit(self.path).path == '/api/admin/crm/organizations':
            return organizations.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/crm/price-grid':return price_grid.handle(self,connect,'GET')
        triage_match = re.fullmatch(r'/api/admin/requests/([0-9a-f-]{36})/triage', urlsplit(self.path).path)
        if triage_match:return request_triage.handle(self,connect,'GET',triage_match.group(1))
        if self.path=='/api/ready':
            ready=operations.ready(DB)
            return self.json_response(200 if ready else 503,{'status':'ready' if ready else 'unavailable'})
        if urlsplit(self.path).path=='/api/auth/me':return authentication.me(self,connect)
        if urlsplit(self.path).path=='/api/admin/my-activity':return own_activity.handle(self,connect,'GET')
        if urlsplit(self.path).path=='/api/admin/client-portal':return client_portal.handle(self,connect,'GET')
        if re.fullmatch(r'/api/admin/client-portal/documents/[0-9a-f-]{36}',self.path):return client_portal.download(self,connect)
        client_ticket=re.fullmatch(r'/api/admin/client-portal/tickets/([0-9a-f-]{36})',self.path)
        if client_ticket:return client_portal.ticket(self,connect,client_ticket.group(1))
        if urlsplit(self.path).path in ('/api/admin/crm/customer-success','/api/admin/direction/customer-success'):return support.handle(self,connect,'GET')
        staff_ticket=re.fullmatch(r'/api/admin/crm/customer-success/([0-9a-f-]{36})',self.path)
        if staff_ticket:return support.handle(self,connect,'GET',staff_ticket.group(1))
        if urlsplit(self.path).path in ('/api/admin/accounts','/api/admin/audit'):return accounts.handle(self,connect,'GET')
        if re.fullmatch(r'/api/admin/billing(?:/milestones|/contracts|/schedule|/receivables|/forecast|/planned-expenses|/saas-receivables|/saas-profitability|/saas-monthly)?',urlsplit(self.path).path): return billing.handle(self,connect,'GET')
        if re.fullmatch(r'/api/admin/missions(?:/eligible|/[0-9a-f-]{36}/activity)?',urlsplit(self.path).path):
            return missions.handle(self,connect,'GET')
        if urlsplit(self.path).path == "/api/admin/direction":
            if not self.admin_authorized(): return
            if self.headers.get("Sec-Fetch-Site") == "cross-site" or (self.headers.get("Origin") and self.headers["Origin"] != self.expected_origin()):
                return self.json_response(403, {"error": "Origine non autorisée."})
            with connect() as db:
                db.execute('BEGIN')
                return self.json_response(200, direction.snapshot(db))
        pdf_match=re.fullmatch(r'/api/admin/quotes/([0-9a-f-]{36})/pdf',urlsplit(self.path).path)
        if pdf_match:return quote_pdf.handle(self,connect,pdf_match.group(1))
        if urlsplit(self.path).path == "/api/admin/quotes":
            return quotes.handle(self, connect, "GET")
        if urlsplit(self.path).path in ("/api/admin/crm","/api/admin/crm/catalogue","/api/admin/crm/saas-offers","/api/admin/crm/saas-subscriptions"):
            return crm.handle(self, connect, "GET")
        change = re.fullmatch(r'/api/admin/crm/saas-subscriptions/([0-9a-f-]{36})/change', urlsplit(self.path).path)
        if change:
            return saas_changes.handle(self, connect, 'GET', change.group(1))
        if re.fullmatch(r'/api/admin/crm/saas-subscriptions/[0-9a-f-]{36}/billing',urlsplit(self.path).path):
            return crm.handle(self,connect,'GET')
        if urlsplit(self.path).path == "/api/admin/consultants":
            return consultants.handle(self, connect, "GET")
        if urlsplit(self.path).path == "/api/admin/tenders":
            return tenders.handle(self, connect, "GET")
        matrix = re.fullmatch(r"/api/admin/tenders/([0-9a-f-]{36})/requirements", urlsplit(self.path).path)
        if matrix:
            return tender_requirements.handle(self, connect, "GET", "matrix", matrix.group(1))
        if self.path == "/api/health":
            self.json_response(200, {"status": "ok", "mode": "local"})
        elif urlsplit(self.path).path == "/api/admin/requests":
            if not self.admin_authorized():
                return
            query = parse_qs(urlsplit(self.path).query)
            status = query.get("status", [""])[0]
            search = query.get("q", [""])[0][:120]
            try:
                page = max(1, min(10000, int(query.get("page", ["1"])[0])))
                page_size = int(query.get("page_size", ["25"])[0])
                if page_size not in (10, 25, 50): raise ValueError()
            except ValueError:
                return self.json_response(400, {"error": "Page invalide."})
            if status and status not in STATUSES:
                return self.json_response(400, {"error": "Statut invalide."})
            need = query.get("besoin", [""])[0]
            if need and need not in NEEDS:
                return self.json_response(400, {"error": "Type de demande invalide."})
            where = "WHERE (? = '' OR status = ?) AND (? = '' OR besoin = ?) AND found(?,nom,org,email,solution,besoin)"
            args = (status, status, need, need, text_search.fold(search))
            period = query.get("period", ["all"])[0]
            if period not in ("all", "30", "90"):
                return self.json_response(400, {"error": "Période invalide."})
            if period != "all":
                where += " AND created_at >= datetime('now', ?)"
                args += (f"-{period} days",)
            can_manage = self.role in ("ADMIN", "COMMERCIAL")
            owner = query.get("owner", [""])[0]
            priority = query.get("priority", [""])[0]
            overdue = query.get("overdue", [""])[0]
            if owner or priority or overdue:
                if not can_manage:
                    return self.json_response(403, {"error": "Permission insuffisante."})
                if len(owner)>36 or priority not in ("", *request_workflow.PRIORITIES) or overdue not in ("", "1"):
                    return self.json_response(400, {"error": "Filtre de suivi invalide."})
                if owner == "mine" and (self.role != "COMMERCIAL" or not self.actor_id):
                    return self.json_response(400, {"error": "Aucun commercial connecté."})
                if owner:
                    where += " AND COALESCE((SELECT owner_id FROM request_workflow WHERE request_id=requests.id),'') = ?"
                    args += ("" if owner=="unassigned" else self.actor_id if owner=="mine" else owner,)
                if priority:
                    where += " AND COALESCE((SELECT priority FROM request_workflow WHERE request_id=requests.id),'NORMALE') = ?"
                    args += (priority,)
                if overdue:
                    where += " AND status NOT IN ('GAGNEE','PERDUE') AND EXISTS (SELECT 1 FROM request_workflow WHERE request_id=requests.id AND due_date<>'' AND due_date<date('now'))"
            with connect() as db:
                db.row_factory = sqlite3.Row
                text_search.register(db)
                counts = dict((x["status"], x["n"]) for x in db.execute("SELECT status,count(*) n FROM requests GROUP BY status"))
                total = db.execute("SELECT count(*) FROM requests " + where, args).fetchone()[0]
                rows = [dict(x) for x in db.execute("SELECT * FROM requests " + where + " ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?", (*args, page_size, (page-1)*page_size))]
                # Cohort metrics use all filtered rows, not the current page.
                metrics = [dict(x) for x in db.execute("""
                    WITH cohort AS (SELECT * FROM requests """ + where + """),
                    first_event AS (
                        SELECT e.request_id, MIN(e.created_at) AS first_at
                        FROM request_events e JOIN cohort c ON c.id=e.request_id
                        GROUP BY e.request_id
                    )
                    SELECT c.besoin AS category, COUNT(*) AS total,
                        SUM(c.status='GAGNEE') AS won, SUM(c.status='PERDUE') AS lost,
                        SUM(c.status='NOUVELLE' AND f.first_at IS NULL) AS untreated,
                        SUM(c.status='NOUVELLE' AND f.first_at IS NULL
                            AND c.created_at <= datetime('now','-2 days')) AS overdue,
                        COUNT(f.first_at) AS treated,
                        SUM(CASE WHEN f.first_at IS NOT NULL THEN
                            MAX(0,(julianday(f.first_at)-julianday(c.created_at))*24) ELSE 0 END) AS treatment_hours
                    FROM cohort c LEFT JOIN first_event f ON f.request_id=c.id
                    GROUP BY c.besoin ORDER BY c.besoin
                    """, args)]
                workload = [dict(x) for x in db.execute("""
                    WITH cohort AS (SELECT * FROM requests """ + where + """)
                    SELECT COALESCE(w.owner_id,'') AS owner_id, COALESCE(a.username,'') AS owner,
                        COUNT(*) AS total, SUM(c.status='GAGNEE') AS won,
                        SUM(c.status NOT IN ('GAGNEE','PERDUE')) AS opened,
                        SUM(c.status NOT IN ('GAGNEE','PERDUE') AND COALESCE(w.priority,'NORMALE')='URGENTE') AS urgent,
                        SUM(CASE WHEN c.status NOT IN ('GAGNEE','PERDUE') AND w.due_date<>'' AND w.due_date<date('now') THEN 1 ELSE 0 END) AS overdue
                    FROM cohort c LEFT JOIN request_workflow w ON w.request_id=c.id
                    LEFT JOIN accounts a ON a.id=w.owner_id
                    GROUP BY COALESCE(w.owner_id,''),COALESCE(a.username,'') ORDER BY owner
                    """,args)] if can_manage else []
                owners = request_workflow.owners(db) if can_manage else []
                ai_triage = can_manage and request_triage.available()
                history = contact_delivery.for_requests(db, [row["id"] for row in rows])
                scores = lead_scoring.for_requests(db, [row["id"] for row in rows]) if can_manage else {}
                for row in rows:
                    row["communications"] = history[row["id"]]
                    if can_manage:
                        row["workflow"] = request_workflow.read(db, row["id"])
                        row["ai_triage"] = ai_triage and bool(row["email"]) and row["besoin"] not in request_triage.EXCLUDED_NEEDS
                        row["conversion"] = request_conversion.read(db, row["id"])
                        row["lead"] = lead_automation.read(db, row["id"])
                        row["conversion_plan"] = None if row["conversion"] else request_conversion.plan(db, row["id"])
                        row["lead_score"] = scores[row["id"]]
            self.json_response(200, {"items": rows, "total": total, "page": page, "counts": counts, "commercial_metrics": metrics, "workflow_owners": owners, "workload": workload, "can_manage_workflow": can_manage, "can_filter_mine": self.role == "COMMERCIAL"})
        else:
            super().do_GET()

    def admin_authorized(self):
        if self.headers.get('Sec-Fetch-Site')=='cross-site' or (self.headers.get('Origin') and self.headers['Origin']!=self.expected_origin()):
            self.json_response(403,{'error':'Origine non autorisée.'});return False
        return accounts.authorize(self,connect,ADMIN_TOKEN)

    @guarded
    def do_PATCH(self):
        triage_match = re.fullmatch(r'/api/admin/requests/([0-9a-f-]{36})/triage', self.path)
        if triage_match:return request_triage.handle(self,connect,'PATCH',triage_match.group(1))
        workflow_match = re.fullmatch(r"/api/admin/requests/([0-9a-f-]{36})/workflow", self.path)
        if workflow_match:
            return request_workflow.handle(self,connect,workflow_match.group(1))
        if re.fullmatch(r'/api/admin/crm/appointments/[0-9a-f-]{36}',self.path):return appointments.handle(self,connect,'PATCH')
        if re.fullmatch(r'/api/admin/crm/tasks/[0-9a-f-]{36}',self.path):return crm_tasks.handle(self,connect,'PATCH')
        staff_ticket=re.fullmatch(r'/api/admin/crm/customer-success/([0-9a-f-]{36})',self.path)
        if staff_ticket:return support.handle(self,connect,'PATCH',staff_ticket.group(1))
        if re.fullmatch(r'/api/admin/crm/email-templates/[0-9a-f-]{36}',self.path):return crm_emails.handle(self,connect,'PATCH')
        if re.fullmatch(r'/api/admin/missions/[0-9a-f-]{36}/renewals/[0-9a-f-]{36}',self.path):return contracts.handle(self,connect,'PATCH')
        if re.fullmatch(r'/api/admin/crm/organizations/[0-9a-f-]{36}',self.path):
            return organizations.handle(self,connect,'PATCH')
        if re.fullmatch(r'/api/admin/accounts/[0-9a-f-]{36}',self.path):return accounts.handle(self,connect,'PATCH')
        if re.fullmatch(r'/api/admin/billing/(?:milestones|schedule|planned-expenses)/[0-9a-f-]{36}',self.path): return billing.handle(self,connect,'PATCH')
        if re.fullmatch(r'/api/admin/missions/(?:[0-9a-f-]{36}|activity/[0-9a-f-]{36})',self.path):
            return missions.handle(self,connect,'PATCH')
        if re.fullmatch(r"/api/admin/quotes/[0-9a-f-]{36}", self.path):
            return quotes.handle(self, connect, "PATCH")
        if re.fullmatch(r"/api/admin/crm/[0-9a-f-]{36}", self.path):
            return crm.handle(self, connect, "PATCH")
        if re.fullmatch(r"/api/admin/consultants/[0-9a-f-]{36}", self.path):
            return consultants.handle(self, connect, "PATCH")
        if re.fullmatch(r"/api/admin/tenders/[0-9a-f-]{36}", self.path):
            return tenders.handle(self, connect, "PATCH")
        requirement = re.fullmatch(r"/api/admin/tenders/requirements/([0-9a-f-]{36})", self.path)
        if requirement:
            return tender_requirements.handle(self, connect, "PATCH", "review", requirement.group(1))
        match = re.fullmatch(r"/api/admin/requests/([0-9a-f-]{36})", self.path)
        if not match:
            return self.json_response(404, {"error": "Route inconnue."})
        if not self.admin_authorized():
            return
        if (self.headers.get("Origin") and self.headers["Origin"] != self.expected_origin()) or self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.json_response(403, {"error": "Origine non autorisée."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024 or self.headers.get_content_type() != "application/json":
                raise ValueError()
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict) or set(payload) != {"status", "previous"} or any(payload[k] not in STATUSES for k in payload):
                raise ValueError()
        except (ValueError, UnicodeError):
            return self.json_response(400, {"error": "Statut invalide."})
        request_id = match.group(1)
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status FROM requests WHERE id=?", (request_id,)).fetchone()
            if not row:
                return self.json_response(404, {"error": "Demande introuvable."})
            if row[0] != payload["previous"]:
                return self.json_response(409, {"error": "La demande a changé. Actualisez la liste."})
            if row[0] != payload["status"]:
                db.execute("UPDATE requests SET status=? WHERE id=?", (payload["status"], request_id))
                event=db.execute("INSERT INTO request_events(request_id,previous_status,new_status) VALUES (?,?,?)", (request_id,row[0],payload["status"]))
                if os.environ.get("DSIG_ENV","REC")=="REC":contact_mail.enqueue_status(db,request_id,event.lastrowid,payload["status"])
        self.json_response(200, {"status": payload["status"]})

    @guarded
    def do_POST(self):
        signature = re.fullmatch(r'/api/admin/quotes/([0-9a-f-]{36})/contract', self.path)
        if signature:return quotes.register_contract(self,connect,signature.group(1))
        transmission = re.fullmatch(r'/api/admin/quotes/([0-9a-f-]{36})/transmission', self.path)
        if transmission:
            return quotes.record_transmission(self,connect,transmission.group(1))
        erasure = re.fullmatch(r'/api/admin/requests/([0-9a-f-]{36})/erase', self.path)
        if erasure:return retention.handle_erasure(self,connect,erasure.group(1))
        triage_match = re.fullmatch(r'/api/admin/requests/([0-9a-f-]{36})/triage', self.path)
        if triage_match:return request_triage.handle(self,connect,'POST',triage_match.group(1))
        conversion = re.fullmatch(r'/api/admin/requests/([0-9a-f-]{36})/convert', self.path)
        if conversion:
            return request_conversion.handle(self,connect,conversion.group(1))
        if self.path=='/api/admin/crm/appointments':return appointments.handle(self,connect,'POST')
        if self.path=='/api/admin/crm/tasks':return crm_tasks.handle(self,connect,'POST')
        if self.path=='/api/admin/crm/price-grid':return price_grid.handle(self,connect,'POST')
        price_decision = re.fullmatch(r'/api/admin/crm/price-grid/([0-9a-f-]{36})/decision', self.path)
        if price_decision:return price_grid.handle(self,connect,'POST',price_decision.group(1))
        if self.path in ('/api/admin/crm/email-templates','/api/admin/crm/emails','/api/admin/crm/emails/preview'):return crm_emails.handle(self,connect,'POST')
        if self.path=='/api/admin/recruitment':return recruitment.handle(self,connect,'POST')
        if self.path=='/api/admin/notifications':return notifications.handle(self,connect,'POST')
        if self.path=='/api/admin/documents':return documents.handle(self,connect,'POST')
        if re.fullmatch(r'/api/admin/documents/[0-9a-f-]{36}/publication',self.path):return document_publications.handle(self,connect,'POST')
        if self.path=='/api/admin/billing/expenses':return treasury.handle(self,connect,'POST')
        if re.fullmatch(r'/api/admin/missions/[0-9a-f-]{36}/renewals',self.path):return contracts.handle(self,connect,'POST')
        if self.path == '/api/admin/crm/organizations':
            return organizations.handle(self,connect,'POST')
        org_conversion = re.fullmatch(r'/api/admin/crm/organizations/([0-9a-f-]{36})/convert', self.path)
        if org_conversion:
            return organizations.convert(self,connect,org_conversion.group(1))
        if self.path in ('/api/auth/activate','/api/auth/login','/api/auth/logout','/api/auth/mfa-setup','/api/auth/mfa-confirm','/api/auth/revoke-others','/api/auth/change-password'):return authentication.handle(self,connect)
        if self.path=='/api/admin/my-activity':return own_activity.handle(self,connect,'POST')
        if self.path=='/api/admin/client-portal':return client_portal.handle(self,connect,'POST')
        request_action=re.fullmatch(r'/api/admin/client-portal/tickets/([0-9a-f-]{36})/(messages|reopen|rating)',self.path)
        if request_action:return client_portal.ticket(self,connect,*request_action.groups())
        if self.path=='/api/admin/accounts':return accounts.handle(self,connect,'POST')
        if self.path=='/api/admin/billing/payment-corrections':return payment_corrections.handle(self,connect,'POST')
        if self.path=='/api/admin/billing/reconciliation':return reconciliation.handle(self,connect,'POST')
        if self.path=='/api/admin/billing/kora-batches':return kora_handoff.handle(self,connect,'POST')
        kora_step=re.fullmatch(r'/api/admin/billing/kora-batches/([0-9a-f-]{36})/(decision|receipt)',self.path)
        if kora_step:return kora_handoff.handle(self,connect,'POST',*kora_step.groups())
        if self.path=='/api/admin/billing/mobile-payments':return mobile_payments.handle(self,connect,'POST')
        mobile_line=re.fullmatch(r'/api/admin/billing/mobile-payments/([0-9a-f-]{36})/decision',self.path)
        if mobile_line:return mobile_payments.handle(self,connect,'POST',mobile_line.group(1))
        if re.fullmatch(r'/api/admin/billing/(?:milestones|invoices|payments|credit-notes|schedule|reminders|planned-expenses|saas-profitability|saas-budget)',self.path): return billing.handle(self,connect,'POST')
        if re.fullmatch(r'/api/admin/billing/saas-receivables/[0-9]{1,18}/(?:receipt|reminder)',self.path):return billing.handle(self,connect,'POST')
        if re.fullmatch(r'/api/admin/missions(?:/[0-9a-f-]{36}/(?:activity|team))?',self.path):
            return missions.handle(self,connect,'POST')
        if self.path == "/api/admin/quotes":
            return quotes.handle(self, connect, "POST")
        if self.path in ("/api/admin/crm","/api/admin/crm/saas-simulation","/api/admin/crm/saas-offers","/api/admin/crm/saas-subscriptions"):
            return crm.handle(self, connect, "POST")
        if self.path=='/api/admin/crm/customer-success':return support.handle(self,connect,'POST')
        ticket_action=re.fullmatch(r'/api/admin/crm/customer-success/([0-9a-f-]{36})/(resolve|reopen|messages|notes)',self.path)
        if ticket_action:return support.handle(self,connect,'POST',*ticket_action.groups())
        if self.path in ('/api/admin/crm/customer-growth','/api/admin/crm/customer-growth/survey','/api/admin/crm/partners','/api/admin/billing/partner-commissions','/api/admin/billing/partner-targets','/api/admin/billing/partner-costs') or re.fullmatch(r'/api/admin/crm/customer-growth/[0-9a-f-]{36}/close',self.path):return crm.handle(self,connect,'POST')
        if re.fullmatch(r'/api/admin/crm/saas-offers/[0-9a-f-]{36}/decision',self.path):
            return crm.handle(self,connect,'POST')
        change = re.fullmatch(r'/api/admin/crm/saas-subscriptions/([0-9a-f-]{36})/change', self.path)
        if change:
            return saas_changes.handle(self, connect, 'POST', change.group(1))
        if re.fullmatch(r'/api/admin/crm/saas-subscriptions/[0-9a-f-]{36}/(?:billing|decision|renewal-contact)',self.path):
            return crm.handle(self,connect,'POST')
        if self.path == "/api/admin/consultants":
            return consultants.handle(self, connect, "POST")
        if self.path == "/api/admin/tenders":
            return tenders.handle(self, connect, "POST")
        matrix = re.fullmatch(r"/api/admin/tenders/([0-9a-f-]{36})/requirements", self.path)
        if matrix:
            return tender_requirements.handle(self, connect, "POST", "matrix", matrix.group(1))
        document = re.fullmatch(r"/api/admin/tenders/([0-9a-f-]{36})/requirements/extract", self.path)
        if document:
            return tender_requirements.handle(self, connect, "POST", "extract", document.group(1))
        if self.path != "/api/requests":
            return self.json_response(404, {"error": "Route inconnue."})
        if (self.headers.get("Origin") and self.headers["Origin"] != self.expected_origin()) or self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.json_response(403, {"error": "Origine non autorisée."})
        if self.headers.get_content_type() != "application/json":
            return self.json_response(415, {"error": "Format non pris en charge."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16000:
                return self.json_response(413, {"error": "Demande trop volumineuse."})
            payload = json.loads(self.rfile.read(size))
            values = validate(payload)
        except (ValueError, UnicodeError):
            return self.json_response(400, {"error": "Veuillez vérifier les champs obligatoires."})
        now = time.monotonic()
        ip = accounts.client_address(self)
        with RATE_LOCK:
            for stale in [k for k,v in RATE.items() if not v or now-v[-1]>=60]:del RATE[stale]
            if ip not in RATE and len(RATE)>=2048:return self.json_response(429,{'error':'Veuillez patienter une minute.'})
            RATE[ip] = [t for t in RATE[ip] if now - t < 60]
            if len(RATE[ip]) >= 5:
                return self.json_response(429, {"error": "Veuillez patienter une minute."})
            RATE[ip].append(now)
        request_id = str(uuid.uuid4())
        try:
            with connect() as db:
                db.execute("INSERT INTO requests (id,nom,org,email,besoin,solution,message,telephone) VALUES (?,?,?,?,?,?,?,?)",
                           (request_id, *(values[k] for k in SIZES), values.get("telephone", "")))
                lead_automation.on_request(db, request_id, values)
                if os.environ.get('DSIG_ENV','REC') == 'REC':
                    contact_mail.enqueue(db, request_id, payload.get('language','fr'), values['besoin'])
        except sqlite3.Error:
            return self.json_response(503, {"error": "Enregistrement indisponible."})
        self.json_response(201, {"id": request_id, "status": "NOUVELLE"})


def automation_preview(today):
    """Dry run of the REC customer follow-ups: counts only, the transaction is always rolled back."""
    db = connect()
    try:
        db.execute('BEGIN IMMEDIATE')
        counts = {'quote_followups': quote_followups.schedule(db, today), 'invoice_reminders': billing_automation.schedule(db, today)}
    finally:
        db.rollback()
        db.close()
    return counts


def export_requests():
    with connect() as db:
        cursor = db.execute("SELECT * FROM requests ORDER BY created_at DESC")
        writer = csv.writer(sys.stdout)
        writer.writerow([x[0] for x in cursor.description])
        for row in cursor:
            writer.writerow([("'" + v) if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v for v in row])


def backup_database(destination):
    path=Path(destination).resolve()
    if path.is_relative_to(ROOT / 'dist') or not DB.is_file():
        raise ValueError('Sauvegarde interdite dans dist ou base inexistante.')
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with sqlite3.connect(DB) as source, sqlite3.connect(path) as target:
            source.backup(target)
            target.execute('PRAGMA journal_mode=DELETE')  # the copy inherits WAL; a backup must be one self-contained file
            if target.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                raise ValueError('Contrôle intégrité échoué.')
    except Exception:
        path.unlink()
        raise


class BoundedHTTPServer(ThreadingHTTPServer):
    """Cap simultaneous handlers; the reverse proxy must provide additional limits."""
    slots=BoundedSemaphore(32)
    request_queue_size=128  # connections the system holds while every handler is busy
    wait=0.5                # longest wait for a free handler
    saturated=False
    def handle_error(self,request,client_address):
        # The default traceback carries the peer address and possibly request data.
        error = sys.exc_info()[1]
        if isinstance(error, (BrokenPipeError, ConnectionResetError)):
            log_event('client_disconnect', error=type(error).__name__)
        else:
            log_event('error', error=type(error).__name__)
    def process_request(self,request,client_address):
        # Once a wait has failed, refuse at once until a handler is free: stuck clients must not stall the queue.
        if not self.slots.acquire(timeout=0 if self.saturated else self.wait):
            if not self.saturated:self.saturated=True;log_event('server_busy')
            self.refuse(request);return
        self.saturated=False
        try:super().process_request(request,client_address)
        except BaseException:self.slots.release();raise
    def refuse(self,request):
        """Explicit 503 instead of a dropped connection."""
        body=json.dumps({'error':'Service momentanément indisponible.'},ensure_ascii=False).encode()
        head=('HTTP/1.1 503 Service Unavailable\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: %d\r\n'
              'Retry-After: 2\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n'%len(body)).encode()
        try:
            request.settimeout(0.05)
            try:request.recv(65536)  # closing with unread input would reset the connection and lose the answer
            except TimeoutError:pass
            request.sendall(head+body)
        except OSError:pass
        self.shutdown_request(request)
    def process_request_thread(self,request,client_address):
        try:super().process_request_thread(request,client_address)
        finally:self.slots.release()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--backup", metavar="FILE", help="Sauvegarde SQLite privée, fichier inexistant")
    parser.add_argument("--backup-encrypted", metavar="FILE", help="Sauvegarde chiffrée, fichier inexistant")
    parser.add_argument("--restore-isolated", nargs=2, metavar=("BACKUP","DESTINATION"), help="Restauration chiffrée vers une nouvelle base isolée")
    parser.add_argument("--verify-encrypted-backup", metavar="FILE", help="REC : vérifier une sauvegarde sans publier de copie SQLite")
    parser.add_argument("--check-db", action="store_true", help="Vérification de l'intégrité SQLite, lecture seule")
    parser.add_argument("--rotate-documents", metavar="COPY", help="Rotation des documents sur une copie isolée, serveur arrêté")
    parser.add_argument("--refresh-notifications", action="store_true", help="Calcul des rappels internes (DEV/REC)")
    parser.add_argument('--send-contact-notifications', action='store_true', help='REC: traiter la file de mails avec configuration JSON sur stdin')
    parser.add_argument('--send-account-invitations', action='store_true', help='REC: traiter invitations de test')
    parser.add_argument('--contact-mail-status', action='store_true', help='Compteurs de la file de mails')
    parser.add_argument('--purge-requests', action='store_true', help='Conservation : lister (aperçu) les demandes inactives à anonymiser ; ajouter --apply pour anonymiser')
    parser.add_argument('--apply', action='store_true', help='Avec --purge-requests : appliquer l’anonymisation')
    parser.add_argument('--automation-preview', action='store_true', help='Compter les relances (devis, factures) que la prochaine planification mettrait en file, sans rien écrire')
    parser.add_argument('--weekly-report', action='store_true', help='Aperçu du rapport hebdomadaire de direction, sans envoi')
    parser.add_argument('--send-weekly-report', action='store_true', help='REC: envoyer le rapport hebdomadaire (configuration JSON sur stdin), une fois par semaine ISO')
    args = parser.parse_args()
    # Until a dedicated production release is approved, deny every entry point
    # before database creation, migration, export, or worker side effects.
    mode = os.environ.get('DSIG_ENV', 'REC')
    if mode not in ('DEV', 'REC'):
        raise SystemExit('Production bloquée : validation de sécurité requise.')
    if sum(bool(x) for x in (args.export,args.backup,args.backup_encrypted,args.restore_isolated,args.verify_encrypted_backup,args.check_db,args.rotate_documents,args.refresh_notifications,args.send_contact_notifications,args.send_account_invitations,args.contact_mail_status,args.weekly_report,args.send_weekly_report,args.automation_preview,args.purge_requests))>1:
        parser.error('Une seule opération à la fois.')
    if args.send_contact_notifications or args.send_account_invitations or args.contact_mail_status:
        if os.environ.get('DSIG_ENV','REC') != 'REC':raise SystemExit('REC uniquement.')
        if args.contact_mail_status:
            with connect() as db:print(json.dumps(dict(db.execute('SELECT state,count(*) FROM contact_mail GROUP BY state').fetchall())))
        else:
            try:print(json.dumps(contact_mail.run(connect,json.loads(sys.stdin.read(8192)),invitations=args.send_account_invitations)))
            except (ValueError, OSError, sqlite3.Error):raise SystemExit('Configuration ou traitement indisponible.')
        return
    if args.weekly_report or args.send_weekly_report:
        if os.environ.get('DSIG_ENV','REC') not in ('DEV','REC'):raise SystemExit('Production bloquée.')
        from datetime import date
        if args.weekly_report:
            with connect() as db:print(weekly_report.render(weekly_report.compute(db,date.today()))[1])
            return
        try:print(weekly_report.send(connect,json.loads(sys.stdin.read(8192))))
        except (ValueError, OSError, sqlite3.Error, AttributeError):raise SystemExit('Configuration ou envoi du rapport indisponible.')
        return
    if args.apply and not args.purge_requests:
        parser.error('--apply exige --purge-requests.')
    if args.purge_requests:
        from datetime import date
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            print(json.dumps(retention.purge(db,date.today(),apply=args.apply)))
        return
    if args.automation_preview:
        from datetime import date
        print(json.dumps(automation_preview(date.today())))
        return
    if args.refresh_notifications:
        if os.environ.get('DSIG_ENV','REC') not in ('DEV','REC'):raise SystemExit('Production bloquée.')
        from datetime import date
        with connect() as db:count=notifications.run(db,date.today())
        print(f'{count} nouvelle(s) notification(s).')
        # Customer follow-ups use the REC contact_mail queue only (same recipient rules as acknowledgements).
        if os.environ.get('DSIG_ENV','REC')=='REC':
            with connect() as db:
                db.execute('BEGIN IMMEDIATE');queued=quote_followups.schedule(db,date.today())
            print(f'{queued} relance(s) de devis planifiée(s).')
            with connect() as db:
                db.execute('BEGIN IMMEDIATE');dunning=billing_automation.schedule(db,date.today())
            print(f'{dunning} relance(s) de facture planifiée(s).')
        return
    if args.rotate_documents:
        path=operations.safe_target(args.rotate_documents,DB,ROOT/'dist');operations.verify(path)
        if DB.exists() and path.samefile(DB):raise ValueError('Copie isolée obligatoire.')
        with sqlite3.connect(path) as db:count=documents.rotate(db)
        print(f'{count} document(s) rechiffré(s) sur la copie isolée.');return
    if args.backup_encrypted:
        operations.encrypted_backup(DB,args.backup_encrypted,ROOT/'dist');print('Sauvegarde chiffrée vérifiée.');return
    if args.verify_encrypted_backup:
        if mode != "REC" or args.apply:
            parser.error("Vérification REC uniquement, sans --apply.")
        from rec_restore_verification import verify_encrypted
        try:
            report = verify_encrypted(args.verify_encrypted_backup, active=DB, served=ROOT/"dist")
        except (ValueError, OSError, sqlite3.Error):
            raise SystemExit("Vérification de sauvegarde impossible.")
        print(json.dumps(report, sort_keys=True));return
    if args.restore_isolated:
        operations.restore_isolated(*args.restore_isolated,DB,ROOT/'dist');print('Restauration isolée vérifiée.');return
    if args.check_db:
        operations.verify(DB);print('Intégrité SQLite vérifiée.');return
    if args.export:
        return export_requests()
    if args.backup:
        backup_database(args.backup)
        print('Sauvegarde vérifiée :',args.backup)
        return
    try:documents.limits();support.delays()
    except ValueError as exc:raise SystemExit(str(exc))
    with connect():
        pass
    apply_journal_mode()
    mode=os.environ.get('DSIG_ENV','REC')
    if mode not in ('DEV','REC'):
        raise SystemExit('Production bloquée : validation de sécurité requise.')
    configured_origin()
    bind='0.0.0.0' if os.environ.get('DSIG_CONTAINER')=='1' else '127.0.0.1'
    server = BoundedHTTPServer((bind, args.port), Handler)
    print(f"DSIG local : http://127.0.0.1:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()

