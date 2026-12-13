"""Offer change during a SaaS subscription (V306).

One transaction ends the current subscription at a period boundary and starts its successor with an
accepted offer. Both stay linked, so the change is never counted as a lost customer. No invoice,
refund or e-mail is produced.
"""
import json
import uuid
from datetime import date

import accounts
import crm

ACTION = 'CHANGEMENT_OFFRE'


def subscription(db, sid):
    row = db.execute('''SELECT s.starts_on,s.ends_on,f.estimate,f.inputs,f.opportunity_id FROM saas_subscriptions s
        JOIN saas_offers f ON f.id=s.offer_id WHERE s.id=?''', (sid,)).fetchone()
    if not row:
        raise LookupError()
    return dict(zip(('start', 'end', 'estimate', 'inputs', 'opportunity'), (*row[:2], json.loads(row[2]), json.loads(row[3]), row[4])))


def blocked(db, sid, current, today):
    """Reason why no change is possible, or ''."""
    events = [r[0] for r in db.execute('SELECT action FROM saas_subscription_events WHERE subscription_id=? ORDER BY version', (sid,))]
    if today >= current['end']:
        return 'Abonnement terminé.'
    if events and events[-1] == 'SUSPENSION':
        return 'Réactivez l’abonnement avant de changer d’offre.'
    if 'RESILIATION' in events:
        return 'Abonnement résilié.'
    if db.execute('SELECT 1 FROM saas_subscription_renewals WHERE predecessor_id=?', (sid,)).fetchone():
        return 'Renouvellement ou changement déjà enregistré.'
    return ''


def boundaries(db, sid, current, today):
    """Future period ends, before the contract end, with no later billing preparation."""
    prepared = db.execute('SELECT COALESCE(MAX(period_end),?) FROM saas_billing_preparations WHERE subscription_id=?', ('', sid)).fetchone()[0]
    return [p['period_end'] for p in crm.subscription_schedule(current['start'], current['end'], current['estimate']) or []
            if today <= p['period_end'] < current['end'] and p['period_end'] >= prepared]


def offers(db, current):
    """Accepted offers, not yet used, for the same opportunity, product and currency."""
    found = []
    for oid, title, raw, inputs, accepted in db.execute('''SELECT f.id,f.title,f.estimate,f.inputs,
            (SELECT substr(e.created_at,1,10) FROM saas_offer_events e WHERE e.offer_id=f.id AND e.status='ACCEPTEE'
             AND e.version=(SELECT MAX(x.version) FROM saas_offer_events x WHERE x.offer_id=f.id)) AS accepted
            FROM saas_offers f WHERE f.opportunity_id=? AND NOT EXISTS(SELECT 1 FROM saas_subscriptions s WHERE s.offer_id=f.id)
            ORDER BY f.created_at''', (current['opportunity'],)).fetchall():
        estimate = json.loads(raw)
        if accepted and json.loads(inputs)['product_id'] == current['inputs']['product_id'] \
                and estimate['currency'] == current['estimate']['currency']:
            found.append({'id': oid, 'title': title, 'accepted_on': accepted, 'mrr': estimate['mrr'], 'currency': estimate['currency'],
                          'cycle': estimate['cycle'], 'estimate': estimate})
    return found


def validate(v):
    if not isinstance(v, dict) or set(v) != {'version', 'offer_id', 'effective_on', 'ends_on', 'reference', 'evidence'} \
            or type(v['version']) is not int or v['version'] < 0:
        raise ValueError()
    for key, limit in (('offer_id', 36), ('effective_on', 10), ('ends_on', 10), ('reference', 500), ('evidence', 1000)):
        if not isinstance(v[key], str) or not v[key].strip() or len(v[key]) > limit or '\x00' in v[key]:
            raise ValueError()
    if str(uuid.UUID(v['offer_id'])) != v['offer_id'] or any(date.fromisoformat(v[k]).isoformat() != v[k] for k in ('effective_on', 'ends_on')):
        raise ValueError()
    return v


def handle(h, connect, method, sid):
    if not h.admin_authorized():
        return
    if h.role != 'ADMIN':
        return h.json_response(403, {'error': 'Changement réservé à un administrateur.'})
    today = date.today().isoformat()
    refuse = lambda message: h.json_response(409, {'error': message})
    try:
        if method == 'POST':
            size = int(h.headers.get('Content-Length', '0'))
            if not 0 < size <= 8000 or h.headers.get_content_type() != 'application/json':
                raise ValueError()
            v = validate(json.loads(h.rfile.read(size)))
        with connect() as db:
            db.execute('BEGIN IMMEDIATE' if method == 'POST' else 'BEGIN')
            current = subscription(db, sid)
            reason = blocked(db, sid, current, today)
            dates, choices = boundaries(db, sid, current, today), offers(db, current)
            version = db.execute('SELECT COALESCE(MAX(version),0) FROM saas_subscription_events WHERE subscription_id=?', (sid,)).fetchone()[0]
            if method == 'GET':
                return h.json_response(200, {'blocked': reason, 'version': version, 'boundaries': dates, 'ends_on': current['end'], 'mrr': current['estimate']['mrr'],
                                             'offers': [{k: x for k, x in o.items() if k != 'estimate'} for o in choices]})
            if reason:
                return refuse(reason)
            if v['version'] != version:
                return refuse('Abonnement modifié. Actualisez.')
            offer = next((o for o in choices if o['id'] == v['offer_id']), None)
            if not offer:
                return refuse('Offre acceptée requise : même opportunité, même solution, même devise, non utilisée.')
            if v['effective_on'] not in dates or v['effective_on'] < offer['accepted_on']:
                return refuse('La date d’effet doit être une fin de période future, sans échéance déjà préparée au-delà.')
            if v['ends_on'] <= v['effective_on'] or not crm.subscription_schedule(v['effective_on'], v['ends_on'], offer['estimate']):
                return refuse('La nouvelle fin doit couvrir un nombre entier de périodes de la nouvelle offre.')
            new = str(uuid.uuid4())
            db.execute('UPDATE saas_subscriptions SET ends_on=? WHERE id=?', (v['effective_on'], sid))
            db.execute('INSERT INTO saas_subscriptions(id,offer_id,starts_on,ends_on,reference,actor) VALUES(?,?,?,?,?,?)',
                       (new, offer['id'], v['effective_on'], v['ends_on'], v['reference'].strip(), h.actor))
            db.execute('INSERT INTO saas_subscription_renewals VALUES(?,?)', (sid, new))
            db.execute('''INSERT INTO saas_subscription_events(subscription_id,version,action,evidence,actor,effective_on,previous_end)
                VALUES(?,?,?,?,?,?,?)''', (sid, version + 1, ACTION, v['evidence'].strip(), h.actor, v['effective_on'], current['end']))
            accounts.event(db, h.actor, 'ABONNEMENT_SAAS_' + ACTION, sid)
        return h.json_response(201, {'id': new, 'predecessor_id': sid, 'effective_on': v['effective_on']})
    except (ValueError, TypeError, UnicodeError):
        return h.json_response(400, {'error': 'Offre, date, référence ou justificatif invalide.'})
    except LookupError:
        return h.json_response(404, {'error': 'Abonnement introuvable.'})
