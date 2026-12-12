"""Triage suggestions: asynchronous, human decided, erased with the request. SIMULATED gateway, synthetic data."""
import os
import threading
import time
import unittest
import uuid
from unittest.mock import patch

import ai_request_triage
import request_triage
import retention
from test_ai_request_triage import CATEGORY, answer
from test_business_routes import BusinessServer
from test_dsig_ai import FakeGateway, env


class RequestTriageTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.gateway = FakeGateway()
        self.addCleanup(self.gateway.close)
        settings = patch.dict(os.environ, env(DSIG_AI_GATEWAY_URL=self.gateway.url, DSIG_AI_FEATURES='request_triage', DSIG_ENV='REC'))
        settings.start()
        self.addCleanup(settings.stop)
        breaker = patch.object(ai_request_triage, 'BREAKER', ai_request_triage._Breaker())
        breaker.start()
        self.addCleanup(breaker.stop)
        self.commercial = self.s.session('COMMERCIAL')
        self.rid = self.request()
        self.path = f'/api/admin/requests/{self.rid}/triage'

    def request(self, need=CATEGORY, message='Auditer la chaîne logistique, écrire à awa@fictive.test'):
        rid = str(uuid.uuid4())
        with self.s.db() as db, db:
            db.execute('INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES(?,?,?,?,?,?,?)',
                       (rid, 'Awa Exemple', 'Société Fictive', 'awa@fictive.test', need, 'Audit', message))
        return rid

    def reply(self, **over):
        self.gateway.responses.append((200, {'model': 'qwen3:1.7b', 'text': answer(**over), 'request_id': 'gw-1'}, {}))

    def ask(self, status=202, path=None):
        return self.s.ok('POST', path or self.path, {}, self.commercial, status)

    def settled(self):
        for _ in range(200):
            found = self.s.ok('GET', self.path, session=self.commercial)['suggestion']
            if found and found['state'] != 'EN_COURS':
                return found
            time.sleep(0.05)
        self.fail('suggestion still running')

    def decide(self, ident, decision, status=200):
        return self.s.ok('PATCH', self.path, {'id': ident, 'decision': decision}, self.commercial, status)

    def listed(self):
        items = self.s.ok('GET', '/api/admin/requests', session=self.commercial)['items']
        return next(x for x in items if x['id'] == self.rid)

    def test_suggestion_changes_nothing_until_a_person_saves(self):
        before = self.listed()
        self.assertTrue(before['ai_triage'])
        self.reply(priorite='HAUTE')
        self.ask()
        found = self.settled()
        self.assertEqual((found['state'], found['category'], found['priority'], found['actor']), ('PRETE', CATEGORY, 'HAUTE', 'COMMERCIAL'))
        sent = self.gateway.requests[0]['json']['prompt']
        for private in ('Awa Exemple', 'Société Fictive', 'awa@fictive.test'):
            self.assertNotIn(private, sent)
        done = self.decide(found['id'], 'VALIDEE')['suggestion']
        self.assertEqual((done['state'], done['decided_by']), ('VALIDEE', 'COMMERCIAL'))
        self.assertEqual(self.listed(), before)
        self.decide(found['id'], 'REJETEE', 409)
        with self.s.db() as db:
            actions = [r[0] for r in db.execute("SELECT action FROM access_events WHERE action LIKE 'IA_TRI_%' ORDER BY id")]
        self.assertEqual(actions, ['IA_TRI_DEMANDE', 'IA_TRI_VALIDEE'])

    def test_failure_is_shown_and_can_be_retried(self):
        self.reply(categorie='Piratage')
        self.ask()
        failed = self.settled()
        self.assertEqual((failed['state'], failed['reason'], failed['summary']), ('ECHEC', 'invalid_output', ''))
        self.assertIn('manuellement', failed['message'])
        self.decide(failed['id'], 'VALIDEE', 409)
        self.reply()
        self.ask()
        self.assertEqual(self.settled()['state'], 'PRETE')

    def test_running_limits_and_stale_recovery(self):
        others = [self.request(), self.request()]
        with self.s.db() as db, db:
            db.execute("INSERT INTO request_triage(id,request_id,state,actor) VALUES('r1',?,'EN_COURS','x')", (self.rid,))
        self.ask(409)
        with self.s.db() as db, db:
            db.execute("INSERT INTO request_triage(id,request_id,state,actor) VALUES('r2',?,'EN_COURS','x')", (others[0],))
        self.ask(429, f'/api/admin/requests/{others[1]}/triage')
        with self.s.db() as db, db:
            db.execute("UPDATE request_triage SET created_at=datetime('now','-11 minutes')")
        self.reply()
        self.ask()
        self.assertEqual(self.settled()['state'], 'PRETE')

    def test_applications_and_unknown_requests_are_refused(self):
        self.ask(409, f"/api/admin/requests/{self.request('Candidature spontanée')}/triage")
        self.ask(404, f'/api/admin/requests/{uuid.uuid4()}/triage')
        self.assertEqual(self.gateway.requests, [])

    def test_disabled_by_default(self):
        with patch.dict(os.environ, {'DSIG_AI_ENABLED': '0'}):
            self.ask(503)
            self.assertFalse(self.listed()['ai_triage'])
        with patch.dict(os.environ, {'DSIG_AI_GATEWAY_KEY': 'court'}), self.assertLogs('dsig.ai', 'ERROR'):
            self.ask(503)
        self.assertEqual(self.gateway.requests, [])

    def test_erasure_removes_the_summary_even_while_running(self):
        release = threading.Event()
        self.addCleanup(release.set)
        real = ai_request_triage.suggest

        def slow(request):
            release.wait(10)
            return real(request)
        self.reply()
        with patch.object(ai_request_triage, 'suggest', slow):
            self.ask()
            worker = next(t for t in threading.enumerate() if getattr(t, '_target', None) is request_triage.finish)
            with self.s.db() as db, db:
                self.assertTrue(retention.anonymize(db, self.rid, 'QA', 'test'))
            release.set()
            worker.join(10)
        self.assertIsNone(self.s.ok('GET', self.path, session=self.commercial)['suggestion'])
        self.ask(409)


if __name__ == '__main__':
    unittest.main()
