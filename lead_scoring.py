"""V292: deterministic, explainable lead score (0-100), computed on read from stored facts only.

The score is ADVISORY. This module never writes: it changes no status, owner, priority or
follow-up, and qualification stays the human action of request_conversion.

How it is built:
- eight factors share 100 points; each one is either documented (points + reason) or missing;
- a missing fact earns nothing, is listed in `missing` with the points it could bring, and is
  counted in `potential`: the score reached if every missing or provisional fact were confirmed;
- `documented` is the share of the 100 points whose facts are known; without any known fact,
  the score is null, never 0.

Never used: name, e-mail, phone, country, nationality, language, organisation name, amounts
(a budget is present or not, amounts of different currencies are never compared), assigned owner,
automatic priority, prepared e-mails (no proof of sending) and personal tasks of other salespeople.
Reasons never quote the message, because a role may read the CRM without reading the requests.
"""
import json
import re

import crm

NOTICE = 'Aide à la décision : qualification humaine obligatoire.'
WEIGHTS = {'besoin': 25, 'besoin_confirme': 10, 'organisation': 10, 'budget': 15,
           'echeance': 10, 'urgence': 10, 'decideur': 10, 'interactions': 10}
LABELS = {'besoin': 'Type de besoin et offre DSIG', 'besoin_confirme': 'Besoin confirmé', 'organisation': 'Organisation',
          'budget': 'Budget', 'echeance': 'Échéance attendue', 'urgence': 'Urgence exprimée', 'decideur': 'Décideur identifié',
          'interactions': 'Interactions enregistrées', 'secteur': 'Secteur de l’organisation'}
APPLICATION = 'Candidature spontanée'
OPEN_OPPORTUNITY = ('PROSPECT', 'QUALIFIE', 'PROPOSITION', 'NEGOCIATION')
CLOSED_REQUEST = ('GAGNEE', 'PERDUE')
# Services sold by DSIG. « Autre demande » says nothing about the need: it is missing information.
SERVICES = {'Mission en régie', 'Projet au forfait', 'Plateforme Analytics / BI', 'Transformation numérique', 'Data & IA',
            'Conseil & expertise', 'Contrôle de gestion & finance', 'Audit & contrôle interne',
            'Avant-vente & appels d’offres', 'Cybersécurité & résilience', 'Formation', 'Demande de devis',
            'Demande de démonstration'}
MODES = {'REGIE': 'régie', 'FORFAIT': 'forfait', 'CONSEIL': 'conseil'}
CHUNK = 500

_MONTH = (r'(?:janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|'
          r'january|february|march|april|may|june|july|august|september|october|november|december)')
_NUMBER = r'(?<!\d)\d[\d .,  ]{0,20}'
AMOUNT = re.compile(_NUMBER + r'(?:k|m|mille|millions?|milliards?)?\s{0,2}(?:de\s|d[\'’])?(?:€|\$|(?:eur|euros?|usd|dollars?|gnf|fg|xof|f ?cfa|francs?)\b)')
# « pour 3 mois » is a duration, not a deadline: a duration only counts after a deadline word.
DEADLINE = re.compile(r'\b(?:avant|d[\'’]ici|sous|échéance|echeance|délai|delai|deadline|before|by|within)\b[^.!?\n]{0,30}?\b\d{1,3} ?(?:jours?|semaines?|mois|days?|weeks?|months?)\b'
                      r'|\b(?:avant|d[\'’]ici|pour|échéance|echeance|livraison|démarrage|demarrage|début|debut|deadline|before|by)\b[^.!?\n]{0,30}?'
                      r'\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}(?:/\d{2,4})?|' + _MONTH + r')\b')
URGENT = re.compile(r'\b(?:urgente?s?|urgences?|urgently|urgency|asap|au plus vite|dès que possible|des que possible|as soon as possible)\b')
NEGATION = re.compile(r'\b(?:pas|non|aucune?|sans|ni|not|no|never|jamais)\b[^.!?\n]{0,20}$')


def says_urgent(text):
    """An explicit, non negated expression of urgency. A negated or absent one proves nothing."""
    text = text.casefold()
    return any(not NEGATION.search(text[max(0, m.start() - 30):m.start()]) for m in URGENT.finditer(text))


def catalogue_entry(solution):
    """Catalogue product named by the request, or None. Exact name match, case and spaces ignored."""
    key = ' '.join(solution.casefold().split())
    return next((p for p in crm.CATALOGUE if key and key in (p['id'], p['name'].casefold())), None)


def evaluate(facts):
    """Pure function: the same facts always give the same score."""
    if facts.get('excluded'):
        return {'eligible': False, 'reason': facts['excluded'], 'score': None, 'potential': None, 'documented': None,
                'factors': [], 'missing': [], 'advisory': True, 'notice': NOTICE}
    factors, missing = [], []

    def known(key, points, reason, provisional=False):
        factors.append({'key': key, 'label': LABELS[key], 'points': points, 'max': WEIGHTS[key], 'reason': reason, 'provisional': provisional})

    def unknown(key, reason):
        missing.append({'key': key, 'label': LABELS[key], 'max': WEIGHTS.get(key, 0), 'reason': reason})

    need, product, text = facts['need'], catalogue_entry(facts['solution']), facts['message'].casefold()
    if need in SERVICES:
        bonus = product is not None or need == 'Demande de devis'
        why = (' ; solution du catalogue DSIG citée' if product else ' ; demande de prix explicite' if bonus else '')
        known('besoin', 25 if bonus else 19, f'« {need} » fait partie des prestations DSIG{why}.')
    elif need == 'Partenariat':
        known('besoin', 10, 'Partenariat : relation à construire, sans achat de prestation exprimé.')
    elif need is None and facts['mode'] in MODES:
        known('besoin', 19, f"Opportunité saisie en mode {MODES[facts['mode']]}, mode de prestation DSIG.")
    else:
        unknown('besoin', 'Le type de prestation attendu n’est pas précisé dans la demande.')

    confirmed = facts['qualification']

    def criterion(key, field, yes, no, hint=None, absent=''):
        if confirmed.get(field) == 'YES':
            known(key, WEIGHTS[key], yes)
        elif confirmed.get(field) == 'NO':
            known(key, 0, no)
        elif hint:
            known(key, hint[0], hint[1], provisional=True)
        else:
            unknown(key, absent)

    criterion('besoin_confirme', 'need', 'Besoin confirmé par un commercial.', 'Un commercial a indiqué que le besoin n’est pas confirmé.',
              absent='Le besoin n’a pas encore été confirmé par un commercial.')
    kind = facts['organization_kind']
    if kind == 'CLIENT':
        known('organisation', 10, 'Organisation déjà cliente dans le référentiel.')
    elif kind:
        known('organisation', 6, 'Organisation connue du référentiel, pas encore cliente.')
    else:
        unknown('organisation', 'L’organisation n’est pas rattachée au référentiel.')
    criterion('budget', 'budget', 'Budget confirmé par un commercial.', 'Un commercial a indiqué que le budget n’est pas confirmé.',
              hint=(8, 'Un montant est mentionné dans la demande ; à confirmer comme budget.') if AMOUNT.search(text) else None,
              absent='Aucun budget renseigné.')
    criterion('echeance', 'timeline', 'Échéance confirmée par un commercial.', 'Un commercial a indiqué que l’échéance n’est pas confirmée.',
              hint=(5, 'Un délai ou une date est mentionné dans la demande ; à confirmer.') if DEADLINE.search(text) else None,
              absent='Aucune échéance renseignée.')
    if facts['human_priority'] == 'URGENTE':
        known('urgence', 10, 'Priorité « URGENTE » choisie par un membre de l’équipe.')
    elif facts['human_priority'] == 'HAUTE':
        known('urgence', 7, 'Priorité « HAUTE » choisie par un membre de l’équipe.')
    elif says_urgent(text):
        known('urgence', 7, 'Urgence exprimée dans le texte de la demande.')
    else:
        unknown('urgence', 'Aucune urgence exprimée ; ce n’est pas un défaut du dossier.')
    criterion('decideur', 'decision_maker', 'Décideur identifié par un commercial.', 'Un commercial a indiqué que le décideur n’est pas identifié.',
              absent='Le décideur n’est pas renseigné.')

    done, points = [], 0
    for condition, value, label in (
            (facts['meetings_done'], 6, 'rendez-vous terminé'), (confirmed.get('demo_status') == 'DONE', 6, 'démonstration réalisée'),
            (facts['quotes_sent'], 5, 'devis transmis avec preuve'), (facts['meetings_planned'], 3, 'rendez-vous planifié'),
            (confirmed.get('demo_status') in ('REQUESTED', 'SCHEDULED'), 3, 'démonstration demandée ou planifiée'),
            (facts['requests'] > 1, 2, 'plusieurs demandes reçues')):
        if condition:
            points += value
            done.append(label)
    if done:
        known('interactions', min(points, WEIGHTS['interactions']), 'Historique enregistré : ' + ', '.join(done) + '.')
    else:
        unknown('interactions', 'Aucun rendez-vous, démonstration ou devis transmis enregistré.')
    unknown('secteur', 'Le secteur n’est enregistré nulle part aujourd’hui ; il n’entre pas dans le calcul.')

    score = sum(f['points'] for f in factors)
    absent = sum(m['max'] for m in missing)
    # Nothing known is not a bad lead: no score at all rather than a misleading 0/100.
    return {'eligible': True, 'reason': '', 'score': score if factors else None, 'documented': 100 - absent,
            'potential': score + absent + sum(f['max'] - f['points'] for f in factors if f['provisional']),
            'factors': factors, 'missing': missing, 'advisory': True, 'notice': NOTICE}


def _grouped(db, sql, ids, key=0):
    """{id: [rows]} for a query holding one {marks} placeholder list, whatever the number of ids."""
    result = {}
    ids = list(ids)
    for start in range(0, len(ids), CHUNK):
        part = ids[start:start + CHUNK]
        for row in db.execute(sql.format(marks=','.join('?' * len(part))), part):
            result.setdefault(row[key], []).append(tuple(row))
    return result


def _human_priority(events):
    """Priority in force when a person chose it; the automatic one (site-web) is not a fact about the lead."""
    previous, chosen = 'NORMALE', ''
    for _, actor, priority in events:
        if actor.startswith('SYSTEME:'):
            chosen = ''
        elif priority != previous:
            chosen = priority
        previous = priority
    return chosen


def _opportunity_facts(db, ids):
    """Facts carried by the opportunity itself, shared by both views."""
    ids = list(dict.fromkeys(ids))
    result = {oid: {'mode': mode, 'status': status, 'qualification': {}, 'organization_kind': '', 'meetings_done': False,
                    'meetings_planned': False, 'quotes_sent': False}
              for oid, rows in _grouped(db, 'SELECT id,mode,status FROM opportunities WHERE id IN ({marks})', ids).items()
              for _, mode, status in rows}
    for oid, rows in _grouped(db, 'SELECT opportunity_id,payload FROM opportunity_qualification WHERE opportunity_id IN ({marks})', ids).items():
        result[oid]['qualification'] = json.loads(rows[0][1])
    for oid, rows in _grouped(db, '''SELECT l.opportunity_id,g.kind FROM organization_links l JOIN organizations g ON g.id=l.organization_id
            WHERE l.opportunity_id IN ({marks})''', ids).items():
        result[oid]['organization_kind'] = rows[0][1]
    for oid, rows in _grouped(db, "SELECT DISTINCT opportunity_id,status FROM appointments WHERE opportunity_id IN ({marks})", ids).items():
        states = {r[1] for r in rows}
        result[oid].update(meetings_done='TERMINE' in states, meetings_planned='PLANIFIE' in states)
    for oid in _grouped(db, '''SELECT DISTINCT q.opportunity_id FROM quotes q JOIN quote_transmissions t ON t.quote_id=q.id
            WHERE q.opportunity_id IN ({marks})''', ids):
        result[oid]['quotes_sent'] = True
    return result


EMPTY = {'mode': '', 'status': '', 'qualification': {}, 'organization_kind': '', 'meetings_done': False,
         'meetings_planned': False, 'quotes_sent': False}
# Every request linked to an opportunity; origin=1 when the request created it.
LINKS = '''SELECT x.oid,x.rid,max(x.origin),r.besoin,r.solution,r.message,r.email<>'' FROM (
    SELECT opportunity_id oid,request_id rid,outcome='CREATED' origin FROM request_leads
    UNION ALL SELECT opportunity_id,request_id,1 FROM request_opportunities) x JOIN requests r ON r.id=x.rid
    WHERE x.oid IN ({marks}) GROUP BY x.oid,x.rid ORDER BY r.created_at,r.rowid'''
PRIORITIES = 'SELECT request_id,actor,priority FROM request_workflow_events WHERE request_id IN ({marks}) ORDER BY id'


def for_opportunities(db, ids):
    """{opportunity id: score}. The most recent commercial request linked to it describes the need."""
    facts, links = _opportunity_facts(db, ids), _grouped(db, LINKS, dict.fromkeys(ids))
    usable = {oid: [r for r in rows if r[6] and r[3] != APPLICATION] for oid, rows in links.items()}
    priorities = _grouped(db, PRIORITIES, [rows[-1][1] for rows in usable.values() if rows])
    result = {}
    for oid, fact in facts.items():
        rows = usable.get(oid, [])
        last = rows[-1] if rows else None
        excluded = ''
        if any(origin and not kept for _, _, origin, _, _, _, kept in links.get(oid, [])):
            excluded = 'Demande d’origine anonymisée : aucun score.'
        elif fact['status'] not in OPEN_OPPORTUNITY:
            excluded = 'Opportunité gagnée ou close : aucun score.'
        result[oid] = evaluate(fact | {
            'excluded': excluded, 'need': last[3] if last else None, 'solution': last[4] if last else '', 'message': last[5] if last else '',
            'human_priority': _human_priority(priorities.get(last[1], [])) if last else '', 'requests': len(rows)})
    return result


def for_requests(db, ids):
    """{request id: score}. The need is the one of this request; CRM facts come from its linked opportunity."""
    ids = list(dict.fromkeys(ids))
    requests = _grouped(db, 'SELECT id,besoin,solution,message,email,status FROM requests WHERE id IN ({marks})', ids)
    linked = {rid: rows[0][1] for rid, rows in _grouped(db, 'SELECT request_id,opportunity_id FROM request_leads WHERE request_id IN ({marks})', ids).items()}
    linked.update({rid: rows[0][1] for rid, rows in _grouped(db, 'SELECT request_id,opportunity_id FROM request_opportunities WHERE request_id IN ({marks})', ids).items()})
    opportunities, links = _opportunity_facts(db, linked.values()), _grouped(db, LINKS, dict.fromkeys(linked.values()))
    priorities = _grouped(db, PRIORITIES, ids)
    result = {}
    for rid, rows in requests.items():
        _, need, solution, message, email, status = rows[0]
        fact = opportunities.get(linked.get(rid), EMPTY)
        excluded = ''
        if need == APPLICATION:
            excluded = 'Candidature spontanée : jamais notée.'
        elif not email:
            excluded = 'Demande anonymisée : aucun score.'
        elif status in CLOSED_REQUEST or (fact['status'] and fact['status'] not in OPEN_OPPORTUNITY):
            excluded = 'Demande ou opportunité close : aucun score.'
        result[rid] = evaluate(fact | {
            'excluded': excluded, 'need': need, 'solution': solution, 'message': message,
            'human_priority': _human_priority(priorities.get(rid, [])),
            'requests': sum(1 for r in links.get(linked.get(rid), []) if r[6] and r[3] != APPLICATION)})
    return result


def sort_key(score):
    """Highest score first, unscored last; callers keep their own order for ties (stable sort)."""
    return (score['score'] is None, -(score['score'] or 0))
