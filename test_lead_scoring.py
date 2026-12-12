"""V292: deterministic advisory lead score, over the real HTTP server and a temporary SQLite file."""
import json
import unittest
from pathlib import Path

import crm
import lead_scoring
import server
from test_business_routes import BusinessServer

ROOT = Path(__file__).resolve().parent


def facts(**changes):
    return lead_scoring.EMPTY | {'excluded': '', 'need': 'Mission en régie', 'solution': '', 'message': '', 'human_priority': '', 'requests': 1} | changes


def points(result):
    return {f['key']: f['points'] for f in result['factors']}


class EvaluationTests(unittest.TestCase):
    def test_weights_cover_exactly_100_points(self):
        self.assertEqual(sum(lead_scoring.WEIGHTS.values()), 100)
        best = lead_scoring.evaluate(facts(need='Demande de devis', organization_kind='CLIENT', human_priority='URGENTE', meetings_done=True, quotes_sent=True,
                                           qualification=dict.fromkeys(crm.CRITERIA, 'YES') | {'demo_status': 'DONE', 'demo_date': '2026-01-01'}))
        self.assertEqual((best['score'], best['potential'], best['documented']), (100, 100, 100))

    def test_missing_is_listed_and_never_scored_as_a_refusal(self):
        result = lead_scoring.evaluate(facts())
        self.assertEqual(points(result), {'besoin': 19})
        self.assertEqual({m['key'] for m in result['missing']}, set(lead_scoring.WEIGHTS) - {'besoin'} | {'secteur'})
        self.assertEqual((result['score'], result['documented'], result['potential']), (19, 25, 94))
        refused = lead_scoring.evaluate(facts(qualification=dict.fromkeys(crm.CRITERIA, 'NO')))
        self.assertEqual(points(refused), {'besoin': 19, 'besoin_confirme': 0, 'budget': 0, 'echeance': 0, 'decideur': 0})
        self.assertLess(refused['potential'], result['potential'])
        unknown = lead_scoring.evaluate(facts(qualification=dict(crm.QUALIFICATION_DEFAULT)))
        self.assertEqual(unknown, result)

    def test_need_types(self):
        for need in server.NEEDS - {lead_scoring.APPLICATION}:
            result = lead_scoring.evaluate(facts(need=need))
            expected = {'Partenariat': {'besoin': 10}, 'Autre demande': {}, 'Demande de devis': {'besoin': 25}}.get(need, {'besoin': 19})
            self.assertEqual(points(result), expected, need)
            self.assertEqual(result['score'] is None, not expected, need)  # nothing known is not 0/100
        self.assertEqual(points(lead_scoring.evaluate(facts(need='Demande de démonstration', solution=' minefleet360 '))), {'besoin': 25})
        self.assertEqual(points(lead_scoring.evaluate(facts(need='Demande de démonstration', solution='Produit inconnu'))), {'besoin': 19})

    def test_text_hints_are_provisional_and_never_quoted(self):
        result = lead_scoring.evaluate(facts(message='C’est urgent. Budget de 50 000 EUR, livraison avant le 15 mars.'))
        self.assertEqual(points(result), {'besoin': 19, 'budget': 8, 'echeance': 5, 'urgence': 7})
        self.assertEqual([f['key'] for f in result['factors'] if f['provisional']], ['budget', 'echeance'])
        self.assertEqual(result['potential'], 91)
        self.assertNotIn('50 000', json.dumps(result, ensure_ascii=False))

    def test_text_detection(self):
        for text, expected in (('besoin urgent', True), ('ASAP please', True), ('ce n’est pas urgent', False), ('aucune urgence', False),
                               ('not urgent', False), ('insurgent', False), ('', False), ('Pas de souci. C’est urgent', True)):
            self.assertEqual(lead_scoring.says_urgent(text), expected, text)
        for text, expected in (('20 000 €', True), ('3 millions de gnf', True), ('$ inconnu', False), ('10 personnes', False), ('appeler le 620 00 00 00', False),
                               ('1.500.000 fcfa', True), ('500 fgx', False)):
            self.assertEqual(bool(lead_scoring.AMOUNT.search(text)), expected, text)
        for text, expected in (('avant le 12/03', True), ('d’ici 3 semaines', True), ('démarrage en janvier', True), ('mission pour 3 mois', False),
                               ('rien à signaler', False), ('livraison le 2027-01-31', True)):
            self.assertEqual(bool(lead_scoring.DEADLINE.search(text)), expected, text)

    def test_detection_stays_fast_on_hostile_text(self):
        import time
        for text in ('1 ' * 2000, 'avant ' * 666, 'pas ' * 1000 + 'urgent', '9' * 4000, 'urgent ' * 570):
            started = time.process_time()
            lead_scoring.evaluate(facts(message=text))
            self.assertLess(time.process_time() - started, 1)

    def test_no_personal_or_origin_fact_is_an_input(self):
        base = lead_scoring.evaluate(facts(message='Besoin'))
        for extra in ({'country': 'Guinée'}, {'nom': 'X'}, {'language': 'en'}, {'owner': 'Y'}, {'telephone': '+224'}):
            self.assertEqual(lead_scoring.evaluate(facts(message='Besoin', **extra)), base)
        self.assertEqual(lead_scoring.evaluate(facts(message='Budget 10 EUR'))['score'], lead_scoring.evaluate(facts(message='Budget 900 000 GNF'))['score'])
        source = (ROOT / 'lead_scoring.py').read_text(encoding='utf-8')
        for word in ('INSERT', 'UPDATE ', 'DELETE', 'country FROM', 'telephone', 'urllib', 'ai_request_triage'):
            self.assertNotIn(word, source)


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.commercial = self.s.session('COMMERCIAL')

    def submit(self, **changes):
        server.RATE.clear()
        payload = dict(nom='Contact fictif', org='Organisation fictive', email='lead@example.invalid', besoin='Mission en régie', solution='',
                       message='Besoin fictif', consent=True, website='') | changes
        code, body = self.s.call('POST', '/api/requests', payload)
        self.assertEqual(code, 201, body)
        return json.loads(body)['id']

    def request(self, rid, session=None):
        return next(x for x in self.s.ok('GET', '/api/admin/requests', session=session or self.commercial)['items'] if x['id'] == rid)

    def prospect(self, oid, query=''):
        return next(x for x in self.s.ok('GET', '/api/admin/crm' + query, session=self.commercial)['items'] if x['id'] == oid)

    def test_request_and_prospect_show_the_same_score_without_any_write(self):
        rid = self.submit(message='Urgent, budget 2 000 EUR')
        before = self.s.fingerprint()
        item = self.request(rid)
        score = item['lead_score']
        self.assertEqual((score['eligible'], score['score'], score['advisory']), (True, 34, True))
        self.assertIn('qualification humaine obligatoire', score['notice'])
        oid = item['lead']['opportunity_id']
        self.assertEqual(self.prospect(oid)['lead_score'], score)
        self.assertEqual(self.prospect(oid, '?sort=score')['lead_score'], score)
        self.assertEqual(self.s.fingerprint(), before)
        self.assertEqual((item['status'], item['lead']['status'], item['workflow']['priority']), ('NOUVELLE', 'PROSPECT', 'NORMALE'))

    def test_only_a_human_priority_counts(self):
        rid = self.submit(besoin='Demande de démonstration', solution='MineFleet360')
        item = self.request(rid)
        self.assertEqual(item['workflow']['priority'], 'HAUTE')
        self.assertNotIn('urgence', points(item['lead_score']))
        path = f'/api/admin/requests/{rid}/workflow'
        self.s.ok('PATCH', path, dict(owner_id='', priority='HAUTE', due_date='', revision=1, note='Échéance retirée'), self.commercial)
        self.assertNotIn('urgence', points(self.request(rid)['lead_score']))
        self.s.ok('PATCH', path, dict(owner_id='', priority='URGENTE', due_date='', revision=2, note='Client pressé'), self.commercial)
        self.assertEqual(points(self.request(rid)['lead_score'])['urgence'], 10)
        self.s.ok('PATCH', path, dict(owner_id='', priority='NORMALE', due_date='', revision=3, note='Retour au calme'), self.commercial)
        self.assertNotIn('urgence', points(self.request(rid)['lead_score']))

    def test_human_qualification_history_and_client_facts(self):
        rid = self.submit(message='Budget 10 EUR')
        oid = self.request(rid)['lead']['opportunity_id']
        row = self.prospect(oid)
        org = self.s.ok('POST', '/api/admin/crm/organizations', dict(name='Client fictif', kind='CLIENT', country='', notes=''), self.commercial, 201)['id']
        qualification = dict(need='YES', budget='NO', decision_maker='YES', timeline='UNKNOWN', demo_status='DONE', demo_date='2026-01-01')
        body = {k: row[k] for k in crm.FIELDS} | dict(version=row['version'], qualification=qualification, organization_id=org)
        self.s.ok('PATCH', '/api/admin/crm/' + oid, body, self.commercial)
        meeting = dict(opportunity_id=oid, title='Cadrage', starts='2026-01-05T10:00:00+00:00', ends='2026-01-05T11:00:00+00:00')
        self.s.ok('POST', '/api/admin/crm/appointments', meeting, self.commercial, 201)
        expected = {'besoin': 19, 'besoin_confirme': 10, 'organisation': 10, 'budget': 0, 'decideur': 10, 'interactions': 9}
        self.assertEqual(points(self.prospect(oid)['lead_score']), expected)
        self.assertEqual(points(self.request(rid)['lead_score']), expected)

    def test_never_scored(self):
        application = self.submit(besoin='Candidature spontanée', email='cv@example.invalid')
        erased = self.submit(email='erase@example.invalid', message='urgent 10 EUR')
        oid = self.request(erased)['lead']['opportunity_id']
        self.s.ok('POST', f'/api/admin/requests/{erased}/erase')
        lost = self.submit(email='lost@example.invalid')
        self.s.ok('PATCH', '/api/admin/requests/' + lost, dict(status='PERDUE', previous='NOUVELLE'), self.commercial)
        won = self.s.chain('won')['opportunity']
        for result, word in ((self.request(application)['lead_score'], 'Candidature'), (self.request(erased)['lead_score'], 'anonymisée'),
                             (self.prospect(oid)['lead_score'], 'anonymisée'), (self.request(lost)['lead_score'], 'close'), (self.prospect(won)['lead_score'], 'close')):
            self.assertEqual((result['eligible'], result['score'], result['factors'], result['missing']), (False, None, [], []))
            self.assertIn(word, result['reason'])

    def test_erased_duplicate_does_not_feed_the_open_prospect(self):
        first = self.submit(message='Besoin')
        second = self.submit(message='Très urgent, 900 EUR')
        oid = self.request(first)['lead']['opportunity_id']
        self.assertEqual(points(self.prospect(oid)['lead_score']), {'besoin': 19, 'budget': 8, 'urgence': 7, 'interactions': 2})
        self.s.ok('POST', f'/api/admin/requests/{second}/erase')
        self.assertEqual(points(self.prospect(oid)['lead_score']), {'besoin': 19})

    def test_manual_opportunity_has_no_request_facts(self):
        oid = self.s.ok('POST', '/api/admin/crm', dict(company='Saisie', contact='', email='', title='T', mode='FORFAIT', skills='', consultant_id='',
                        next_action='', followup='', notes='urgent 10 EUR', status='PROSPECT'), self.commercial, 201)['id']
        self.assertEqual(points(self.prospect(oid)['lead_score']), {'besoin': 19})

    def test_sort_by_score_spans_pages_and_validates(self):
        for i in range(12):
            self.submit(email=f's{i}@example.invalid', org=f'Org {i:02d}', message='urgent' if i == 7 else 'calme', besoin='Partenariat' if i == 3 else 'Formation')
        won = self.s.chain('won')['opportunity']
        first = self.s.ok('GET', '/api/admin/crm?sort=score&page_size=10', session=self.commercial)
        second = self.s.ok('GET', '/api/admin/crm?sort=score&page_size=10&page=2', session=self.commercial)
        rows = first['items'] + second['items']
        self.assertEqual((first['total'], len(first['items']), len({r['id'] for r in rows})), (13, 10, 13))
        self.assertEqual(rows[0]['company'], 'Org 07')
        self.assertEqual((rows[-2]['company'], rows[-1]['id']), ('Org 03', won))
        self.assertEqual(self.s.ok('GET', '/api/admin/crm', session=self.commercial), self.s.ok('GET', '/api/admin/crm?sort=followup', session=self.commercial))
        self.s.ok('GET', '/api/admin/crm?sort=company', session=self.commercial, status=400)
        original = crm.SCORE_SORT_LIMIT
        self.addCleanup(setattr, crm, 'SCORE_SORT_LIMIT', original)
        crm.SCORE_SORT_LIMIT = 12
        self.s.ok('GET', '/api/admin/crm?sort=score', session=self.commercial, status=400)

    def test_roles(self):
        rid = self.submit()
        self.assertNotIn('lead_score', self.request(rid, self.s.session('RH')))
        for role in ('ADMIN', 'DIRECTION'):
            data = self.s.ok('GET', '/api/admin/crm', session=self.s.session(role))
            self.assertIn('lead_score', data['items'][0])
        self.assertEqual(self.s.ok('GET', '/api/admin/crm?q=introuvable', session=self.commercial)['items'], [])

    def test_batches_above_the_sqlite_variable_chunk(self):
        with self.s.db() as db, db:
            ids = [f'{i:036d}' for i in range(lead_scoring.CHUNK * 2 + 3)]
            db.executemany("""INSERT INTO opportunities(id,company,contact,email,title,mode,skills,consultant_id,next_action,followup,notes,status)
                VALUES(?,'C','','','T','REGIE','','','','','','PROSPECT')""", [(i,) for i in ids])
            self.assertEqual(set(lead_scoring.for_opportunities(db, ids)), set(ids))
            self.assertEqual((lead_scoring.for_opportunities(db, []), lead_scoring.for_requests(db, [])), ({}, {}))


if __name__ == '__main__':
    unittest.main()
