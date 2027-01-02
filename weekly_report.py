"""Weekly management report (internal email), computed from the REC database.

Aggregates only, plus company/title of overdue follow-ups: no contact names, emails
or message contents. One send per ISO week (idempotent), via the existing Resend config.
"""
import html
import json
import re
import urllib.request
from datetime import date, timedelta
from decimal import Decimal

import contact_mail
import credit_notes

STAGES = (('PROSPECT', 'Prospect'), ('QUALIFIE', 'Qualifié'), ('PROPOSITION', 'Proposition'),
          ('NEGOCIATION', 'Négociation'), ('GAGNE', 'Gagné'), ('EN_MISSION', 'En mission'),
          ('TERMINE', 'Terminé'), ('PERDU', 'Perdu'))
OPEN = ('PROSPECT', 'QUALIFIE', 'PROPOSITION', 'NEGOCIATION')
ADDRESS = r'[A-Za-z0-9.!+_-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS weekly_reports (
        week TEXT PRIMARY KEY, state TEXT NOT NULL, provider_id TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')


def week_of(today):
    year, week, _ = today.isocalendar()
    return f'{year}-W{week:02d}'


def compute(db, today):
    start, end = (today - timedelta(days=7)).isoformat(), today.isoformat()
    one = lambda sql, args=(): db.execute(sql, args).fetchone()[0] or 0
    period = (start, end)
    report = {'week': week_of(today), 'start': start, 'end': end}
    report['requests'] = one("SELECT count(*) FROM requests WHERE date(created_at)>=? AND date(created_at)<?", period)
    report['requests_by_need'] = db.execute("""SELECT besoin,count(*) FROM requests WHERE date(created_at)>=? AND date(created_at)<?
        GROUP BY besoin ORDER BY count(*) DESC,besoin""", period).fetchall()
    report['auto_leads'] = one("SELECT count(*) FROM request_leads WHERE outcome='CREATED' AND date(created_at)>=? AND date(created_at)<?", period)
    report['duplicates'] = one("SELECT count(*) FROM request_leads WHERE outcome='DUPLICATE' AND date(created_at)>=? AND date(created_at)<?", period)
    report['qualified'] = one("""SELECT count(*) FROM (SELECT created_at FROM request_opportunities
        UNION ALL SELECT created_at FROM request_attachments) WHERE date(created_at)>=? AND date(created_at)<?""", period)
    report['pipeline'] = dict(db.execute('SELECT status,count(*) FROM opportunities GROUP BY status').fetchall())
    # Every edit of an opportunity stores an event: only a change into the status counts, not later edits.
    entered = """SELECT count(DISTINCT e.opportunity_id) FROM opportunity_events e
        WHERE e.status=? AND date(e.created_at)>=? AND date(e.created_at)<?
        AND e.status IS NOT (SELECT p.status FROM opportunity_events p
            WHERE p.opportunity_id=e.opportunity_id AND p.id<e.id ORDER BY p.id DESC LIMIT 1)"""
    report['won'] = one(entered, ('GAGNE', *period))
    report['lost'] = one(entered, ('PERDU', *period))
    report['quotes_sent'] = one("SELECT count(*) FROM quote_transmissions WHERE date(created_at)>=? AND date(created_at)<?", period)
    report['untreated_48h'] = one("""SELECT count(*) FROM requests r WHERE r.status='NOUVELLE'
        AND datetime(r.created_at,'+2 days')<=datetime(?) AND NOT EXISTS(SELECT 1 FROM request_events e WHERE e.request_id=r.id)""", (end,))
    report['overdue_followups'] = [list(r) for r in db.execute(f"""SELECT company,title,followup FROM opportunities
        WHERE status IN ({','.join('?' * len(OPEN))}) AND followup<>'' AND followup<? ORDER BY followup LIMIT 10""", (*OPEN, end))]
    report['overdue_followups_total'] = one(f"""SELECT count(*) FROM opportunities WHERE status IN ({','.join('?' * len(OPEN))})
        AND followup<>'' AND followup<?""", (*OPEN, end))
    receivables = {}
    for iid, amount, currency in db.execute('''SELECT i.id,i.amount,q.currency FROM invoices i JOIN missions m ON m.id=i.mission_id
            JOIN quotes q ON q.id=m.quote_id WHERE i.due_date<?''', (end,)):
        balance = credit_notes.balance(db, iid, amount)
        if balance > 0:
            receivables[currency] = receivables.get(currency, Decimal(0)) + balance
    report['overdue_receivables'] = {c: str(v) for c, v in sorted(receivables.items())}
    return report


def render(r):
    open_total = sum(r['pipeline'].get(k, 0) for k in OPEN)
    lines = [
        f"Rapport hebdomadaire DSIG — semaine {r['week']} ({r['start']} → {r['end']}, fin exclue)", '',
        'ACTIVITÉ COMMERCIALE',
        f"- Demandes reçues : {r['requests']}" + (' (' + ', '.join(f'{n} {k}' for k, n in r['requests_by_need']) + ')' if r['requests_by_need'] else ''),
        f"- Prospects CRM créés automatiquement : {r['auto_leads']} (rattachés à un prospect existant : {r['duplicates']})",
        f"- Demandes qualifiées en opportunité : {r['qualified']}",
        f"- Devis transmis : {r['quotes_sent']}",
        f"- Opportunités gagnées : {r['won']} · perdues : {r['lost']}", '',
        f'PIPELINE ACTUEL ({open_total} ouvertes)',
        *[f'- {label} : {r["pipeline"].get(key, 0)}' for key, label in STAGES], '',
        'POINTS D’ATTENTION',
        f"- Demandes sans traitement depuis plus de 48 h : {r['untreated_48h']}",
        f"- Relances commerciales en retard : {r['overdue_followups_total']}",
        *[f'  · {company} — {title} (relance prévue le {day})' for company, title, day in r['overdue_followups']],
        '- Créances échues non encaissées : ' + (', '.join(f'{v} {c}' for c, v in r['overdue_receivables'].items()) or 'aucune'),
        '', 'Indicateurs opérationnels calculés sur la base de recette ; ils ne constituent pas un état comptable.',
    ]
    text = '\n'.join(lines)
    subject = f"[DSIG] Rapport hebdomadaire {r['week']}"
    body = '<pre style="font-family:Arial,sans-serif;white-space:pre-wrap">' + html.escape(text) + '</pre>'
    return subject, text, body


def recipients(cfg):
    extra = cfg.get('report_recipients', [])
    if not isinstance(extra, list) or len(extra) > 10 or not all(isinstance(x, str) and re.fullmatch(ADDRESS, x) for x in extra):
        raise ValueError('Invalid report recipients')
    return extra or [cfg['test_recipient']]


def deliver(cfg, week, subject, text, body):
    message = {'from': cfg['sender'], 'to': recipients(cfg), 'subject': subject, 'text': text, 'html': body}
    req = urllib.request.Request('https://api.resend.com/emails', data=json.dumps(message).encode(),
        headers={'Authorization': 'Bearer ' + cfg['api_key'], 'Content-Type': 'application/json', 'User-Agent': 'DSIG-REC/1.0',
                 'Idempotency-Key': 'dsig-rec/weekly-report/' + week}, method='POST')
    with urllib.request.build_opener(contact_mail.NoRedirect).open(req, timeout=15) as response:
        identifier = json.loads(response.read(4096))['id']
    if not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9-]{1,100}', identifier):
        raise ValueError('Invalid provider response')
    return identifier


def send(connect, raw_cfg, today=None, deliver=deliver):
    """Send at most one report per ISO week. Returns 'SENT' or 'ALREADY_SENT'."""
    cfg = contact_mail.config({k: v for k, v in raw_cfg.items() if k != 'report_recipients'}) | (
        {'report_recipients': raw_cfg['report_recipients']} if 'report_recipients' in raw_cfg else {})
    recipients(cfg)
    today = today or date.today()
    week = week_of(today)
    with connect() as db:
        schema(db)
        if db.execute("SELECT 1 FROM weekly_reports WHERE week=? AND state='ACCEPTED'", (week,)).fetchone():
            return 'ALREADY_SENT'
        subject, text, body = render(compute(db, today))
    identifier = deliver(cfg, week, subject, text, body)
    with connect() as db:
        db.execute("""INSERT INTO weekly_reports(week,state,provider_id) VALUES (?,'ACCEPTED',?)
            ON CONFLICT(week) DO UPDATE SET state='ACCEPTED',provider_id=excluded.provider_id""", (week, identifier))
    return 'SENT'


def csv_rows(r):
    rows = [('Période', 'Semaine', r['week']), ('Période', 'Début', r['start']), ('Période', 'Fin (exclue)', r['end']),
            ('Activité', 'Demandes reçues', r['requests'])]
    rows += [('Demandes par besoin', need, n) for need, n in r['requests_by_need']]
    rows += [('Activité', 'Prospects CRM créés automatiquement', r['auto_leads']),
             ('Activité', 'Rattachés à un prospect existant', r['duplicates']),
             ('Activité', 'Demandes qualifiées en opportunité', r['qualified']),
             ('Activité', 'Devis transmis', r['quotes_sent']),
             ('Activité', 'Opportunités gagnées', r['won']), ('Activité', 'Opportunités perdues', r['lost'])]
    rows += [('Pipeline actuel', label, r['pipeline'].get(key, 0)) for key, label in STAGES]
    rows += [('Points d’attention', 'Demandes sans traitement depuis plus de 48 h', r['untreated_48h']),
             ('Points d’attention', 'Relances commerciales en retard', r['overdue_followups_total'])]
    rows += [('Relance en retard', f'{company} — {title}', day) for company, title, day in r['overdue_followups']]
    rows += [('Créances échues non encaissées', currency, value) for currency, value in r['overdue_receivables'].items()]
    return rows


def handle(h, connect):
    """GET /api/admin/direction/weekly-report?date=YYYY-MM-DD[&format=csv] (direction read permission)."""
    import accounts
    import csv
    import io
    from urllib.parse import parse_qs, urlsplit
    if not h.admin_authorized():
        return
    query = parse_qs(urlsplit(h.path).query)
    try:
        if set(query) - {'date', 'format'} or any(len(v) != 1 for v in query.values()):
            raise ValueError()
        raw, fmt = query.get('date', [''])[0], query.get('format', ['json'])[0]
        day = date.fromisoformat(raw) if raw else date.today()
        if (raw and day.isoformat() != raw) or not 2000 <= day.year <= 2099 or fmt not in ('json', 'csv'):
            raise ValueError()
    except ValueError:
        return h.json_response(400, {'error': 'Date ou format invalide.'})
    with connect() as db:
        report = compute(db, day)
    if not accounts.allowed(h.role, 'crm', 'GET'):
        report['overdue_followups'] = []  # company names only for roles that may read the CRM
    if fmt == 'json':
        return h.json_response(200, report)
    output = io.StringIO()
    writer = csv.writer(output, delimiter=';')
    writer.writerow(('Section', 'Indicateur', 'Valeur'))
    for row in csv_rows(report):
        writer.writerow(["'" + c if isinstance(c, str) and c[:1] in ('=', '+', '-', '@', '\t', '\r') else c for c in row])
    body = output.getvalue().encode('utf-8-sig')
    h.send_response(200)
    h.send_header('Content-Type', 'text/csv; charset=utf-8')
    h.send_header('Content-Disposition', f'attachment; filename="rapport-direction-{report["week"]}.csv"')
    h.send_header('Cache-Control', 'no-store')
    h.send_header('Content-Length', str(len(body)))
    h.end_headers()
    h.wfile.write(body)
