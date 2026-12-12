"""V295: read-only commercial acquisition cockpit (GET /api/admin/crm/acquisition).

Cohort reading: the period selects the commercial web requests RECEIVED between `from` and `to`
(UTC days, both included), then every later step is observed up to now for that same cohort.
Two units, never mixed inside one rate:
- request: received, with a prospect created, attached to an existing opportunity;
- prospect: an opportunity that one of these requests created (automatic lead or conversion).
Every numerator is a subset of its denominator, so no rate can exceed 100 %; a rate whose
denominator is 0 is null. Spontaneous applications are excluded and only counted apart.
Anonymised requests stay counted: date, need and status are kept for statistics (retention.py).
Amounts are listed per currency and never added across currencies.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from statistics import median
from urllib.parse import parse_qs, urlsplit
import sqlite3

import lead_scoring
import quotes

DEFAULT_DAYS, MAX_DAYS = 90, 366
APPLICATION = lead_scoring.APPLICATION
QUALIFIED = ('QUALIFIE', 'PROPOSITION', 'NEGOCIATION', 'GAGNE', 'EN_MISSION', 'TERMINE')
UNKNOWN = 'Non renseigné'
DEFINITIONS = {
    'requests': ('Demandes reçues', 'Demandes commerciales reçues pendant la période, par le site public ou l’application, hors candidatures spontanées ; les demandes anonymisées restent comptées.'),
    'prospects': ('Prospects créés', 'Opportunités CRM créées par ces demandes, automatiquement ou par conversion. Une demande rattachée à une opportunité existante n’en crée pas.'),
    'qualified': ('Prospects qualifiés', 'Prospects ayant atteint l’étape Qualifié ou une étape ultérieure, même s’ils ont été perdus ensuite.'),
    'appointments': ('Avec rendez-vous', 'Prospects ayant au moins un rendez-vous planifié ou terminé ; les rendez-vous annulés sont exclus.'),
    'quotes': ('Avec devis', 'Prospects ayant au moins un devis proposé, accepté ou refusé ; les brouillons sont exclus.'),
    'contracts': ('Contrat signé', 'Prospects ayant au moins un contrat signé enregistré sur un devis accepté.'),
    'lost': ('Perdus', 'Prospects actuellement au statut Perdu.'),
}
RATES = (
    ('request_to_prospect', 'Demandes ayant créé un prospect', 'Demandes ayant créé au moins un prospect ÷ demandes reçues.'),
    ('prospect_to_qualified', 'Prospects qualifiés', 'Prospects qualifiés ÷ prospects créés.'),
    ('prospect_to_appointment', 'Prospects avec rendez-vous', 'Prospects avec rendez-vous ÷ prospects créés.'),
    ('prospect_to_quote', 'Prospects avec devis', 'Prospects avec devis ÷ prospects créés.'),
    ('quote_to_contract', 'Devis conclus', 'Prospects avec contrat signé ÷ prospects avec devis.'),
    ('prospect_to_contract', 'Prospects avec contrat', 'Prospects avec contrat signé ÷ prospects créés.'),
    ('prospect_to_lost', 'Prospects perdus', 'Prospects perdus ÷ prospects créés.'),
)
DELAY = 'Temps écoulé entre la réception et le premier changement de statut de la demande, en heures. Médiane des seules demandes déjà traitées.'
ORIGIN = 'Seul le canal d’entrée est enregistré : site public (demandes transférées au CRM) ou formulaire de l’application. La page, la campagne et le site référent ne le sont pas : ils sont inconnus.'
SECTOR = 'Secteur de la solution du catalogue citée dans la demande. Le secteur de l’organisation n’est pas enregistré.'


def period(query, today):
    """(start, end) included, or ValueError. Both bounds or none; at most MAX_DAYS days; never in the future."""
    if set(query) - {'from', 'to'} or any(len(v) != 1 for v in query.values()) or len(query) == 1:
        raise ValueError()
    if not query:
        return today - timedelta(days=DEFAULT_DAYS - 1), today
    start, end = (date.fromisoformat(query[k][0]) for k in ('from', 'to'))
    if (start.isoformat(), end.isoformat()) != (query['from'][0], query['to'][0]) or not start <= end <= today or (end - start).days >= MAX_DAYS:
        raise ValueError()
    return start, end


def rate(numerator, denominator):
    return {'numerator': numerator, 'denominator': denominator,
            'percent': round(100 * numerator / denominator, 1) if denominator else None}


def compute(db, start, end):
    """Everything is read in the caller's transaction, so the counters describe one single state."""
    cohort_sql = 'SELECT id FROM requests WHERE besoin<>? AND date(created_at) BETWEEN ? AND ?'
    args = (APPLICATION, start.isoformat(), end.isoformat())
    requests = {r[0]: tuple(r[1:]) for r in db.execute(
        f'SELECT id,besoin,solution FROM requests WHERE id IN ({cohort_sql})', args)}
    # A request can create two prospects (automatic lead moved by hand, then converted): count requests and prospects apart.
    origin = {}
    for oid, rid in db.execute(f'''SELECT opportunity_id,request_id FROM request_leads WHERE outcome='CREATED' AND request_id IN ({cohort_sql})
            UNION SELECT opportunity_id,request_id FROM request_opportunities WHERE request_id IN ({cohort_sql})''', args * 2):
        origin[oid] = rid
    web = {r[0] for r in db.execute(f'SELECT request_id FROM request_leads WHERE request_id IN ({cohort_sql})', args)}
    # contact_import.py audits each request brought from the public site; nothing else tells the channels apart.
    public = {r[0] for r in db.execute("SELECT resource FROM access_events WHERE action='DEMANDE_IMPORTEE'")} & set(requests)
    attached = db.execute(f"SELECT count(*) FROM request_leads WHERE outcome='DUPLICATE' AND request_id IN ({cohort_sql})", args).fetchone()[0]

    among = lambda sql, values=(): {r[0] for r in db.execute(sql, values)} & set(origin)
    marks = ','.join('?' * len(QUALIFIED))
    steps = {
        'qualified': among(f'''SELECT opportunity_id FROM opportunity_events WHERE status IN ({marks})
            UNION SELECT id FROM opportunities WHERE status IN ({marks})
            UNION SELECT opportunity_id FROM request_opportunities''', QUALIFIED * 2),
        'appointments': among("SELECT opportunity_id FROM appointments WHERE status<>'ANNULE'"),
        'quotes': among("SELECT opportunity_id FROM quotes WHERE status<>'BROUILLON'"),
        'contracts': among('SELECT q.opportunity_id FROM quotes q JOIN signed_contracts c ON c.quote_id=q.id'),
        'lost': among("SELECT id FROM opportunities WHERE status='PERDU'"),
    }
    # A signed contract always comes from an accepted quote; the union keeps the rate below 100 % on any legacy row.
    steps['quotes'] |= steps['contracts']
    counts = {'requests': len(requests), 'prospects': len(origin), **{k: len(v) for k, v in steps.items()}}
    creators = set(origin.values())
    pairs = {'request_to_prospect': (len(creators), len(requests)), 'quote_to_contract': (counts['contracts'], counts['quotes']),
             **{key: (counts[step], len(origin)) for key, step in (
                 ('prospect_to_qualified', 'qualified'), ('prospect_to_appointment', 'appointments'), ('prospect_to_quote', 'quotes'),
                 ('prospect_to_contract', 'contracts'), ('prospect_to_lost', 'lost'))}}

    def breakdown(label):
        groups = {}
        empty = {'requests': 0, 'prospects': 0, 'qualified': 0, 'contracts': 0, 'lost': 0}
        for rid, values in requests.items():
            groups.setdefault(label(*values), dict(empty))['requests'] += 1
        for oid, rid in origin.items():
            group = groups[label(*requests[rid])]
            group['prospects'] += 1
            for step in ('qualified', 'contracts', 'lost'):
                group[step] += oid in steps[step]
        return [{'label': k, **v} for k, v in sorted(groups.items(), key=lambda x: (x[0] == UNKNOWN, -x[1]['requests'], x[0]))]

    delays = [max(0.0, r[0]) for r in db.execute(f'''SELECT (julianday(min(e.created_at))-julianday(r.created_at))*24
        FROM requests r JOIN request_events e ON e.request_id=r.id WHERE r.id IN ({cohort_sql}) GROUP BY r.id''', args)]

    amounts = {}
    db.row_factory = sqlite3.Row
    for q in db.execute('SELECT q.* FROM quotes q JOIN signed_contracts c ON c.quote_id=q.id').fetchall():
        if q['opportunity_id'] in origin:
            group = amounts.setdefault(q['currency'], [0, Decimal(0)])
            group[0] += 1
            group[1] += Decimal(quotes.calculate(q)['revenue'])

    manual = db.execute('''SELECT count(*) FROM opportunities o WHERE date(o.created_at) BETWEEN ? AND ?
        AND NOT EXISTS(SELECT 1 FROM request_leads l WHERE l.opportunity_id=o.id AND l.outcome='CREATED')
        AND NOT EXISTS(SELECT 1 FROM request_opportunities c WHERE c.opportunity_id=o.id)''', args[1:]).fetchone()[0]
    applications = db.execute('SELECT count(*) FROM requests WHERE besoin=? AND date(created_at) BETWEEN ? AND ?', args).fetchone()[0]
    sector = lambda need, solution: (lead_scoring.catalogue_entry(solution) or {'sector': UNKNOWN})['sector']
    return {
        'period': {'from': start.isoformat(), 'to': end.isoformat(), 'timezone': 'UTC', 'max_days': MAX_DAYS},
        'counts': [{'key': k, 'label': label, 'value': counts[k], 'definition': text} for k, (label, text) in DEFINITIONS.items()],
        'rates': [{'key': k, 'label': label, 'definition': text, **rate(*pairs[k])} for k, label, text in RATES],
        'attached_requests': attached, 'applications_excluded': applications,
        'origin': {'definition': ORIGIN, 'detail_recorded': False, 'manual_opportunities': manual, 'items': [
            {'label': 'Site public', 'requests': len(public)}, {'label': 'Formulaire de l’application', 'requests': len(web - public)},
            {'label': 'Inconnue', 'requests': len(set(requests) - web - public)}]},
        'delay': {'definition': DELAY, 'treated': len(delays), 'untreated': len(requests) - len(delays),
                  'median_hours': round(median(delays), 1) if delays else None},
        'by_need': breakdown(lambda need, solution: need),
        'by_sector': {'definition': SECTOR, 'items': breakdown(sector)},
        'signed_amounts': [{'currency': c, 'contracts': n, 'amount': str(total)} for c, (n, total) in sorted(amounts.items())],
    }


def handle(h, connect):
    if not h.admin_authorized():
        return
    try:
        start, end = period(parse_qs(urlsplit(h.path).query, keep_blank_values=True), datetime.now(timezone.utc).date())
    except ValueError:
        return h.json_response(400, {'error': f'Période invalide : deux dates, {MAX_DAYS} jours au plus, sans date future.'})
    with connect() as db:
        db.execute('BEGIN')
        result = compute(db, start, end)
    return h.json_response(200, result)
