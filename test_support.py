"""Support centre (V334): threads, internal notes, states, deadlines, alerts and client satisfaction."""
import json
import os
import sqlite3
import threading
import unittest
from datetime import date, timedelta
from unittest.mock import patch

import alerts
import client_portal
import notifications
import server
import support
from test_business_routes import ZERO, BusinessServer

PORTAL = '/api/admin/client-portal'
CRM = '/api/admin/crm/customer-success'
SECRET = 'NOTE-SECRETE-7431'
TODAY = date.today()


class SupportCase(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.a, self.b = self.s.chain('sup-a'), self.s.chain('sup-b')
        self.client = self.s.session('CLIENT', 'client-a', organization=self.a['organization'])
        self.other = self.s.session('CLIENT', 'client-b', organization=self.b['organization'])
        self.sales = self.s.session('COMMERCIAL', 'sales')
        self.ticket = self.open(self.client)

    def open(self, session, title='Panne'):
        return self.s.ok('POST', PORTAL, dict(title=title, description='Accès impossible'), session, 201)['id']

    def staff(self, ticket=None, session=None):
        return self.s.ok('GET', f'{CRM}/{ticket or self.ticket}', session=session or self.sales)

    def version(self, ticket=None):
        return self.staff(ticket)['ticket']['version']

    def act(self, action, expected=200, /, *, ticket=None, session=None, **body):
        """One staff action with the current version unless told otherwise."""
        ticket = ticket or self.ticket
        if action != 'notes' and 'version' not in body:
            body['version'] = self.version(ticket)
        path = f'{CRM}/{ticket}' + (f'/{action}' if action else '')
        return self.s.ok('POST' if action else 'PATCH', path, body, session or self.sales, expected)

    def resolve(self, status=200, ticket=None, **extra):
        return self.act('resolve', status, ticket=ticket, **dict(resolution=SECRET, csat=None, nps=None, feedback_note='') | extra)

    def portal(self, action='', payload=None, session=None, status=None, ticket=None):
        path = f'{PORTAL}/tickets/{ticket or self.ticket}' + (f'/{action}' if action else '')
        return self.s.ok('POST' if action else 'GET', path, payload, session or self.client, status or (201 if action == 'messages' else 200))

    def seen(self):
        return self.portal()['version']

    def state(self, ticket=None):
        return self.staff(ticket)['ticket']['status']

    def sql(self, statement, *values):
        with self.s.db() as db, db:
            return db.execute(statement, values).fetchall()


class ThreadTests(SupportCase):
    def test_exchange_is_ordered_and_names_no_colleague(self):
        self.portal('messages', {'body': 'Toujours en panne\ndepuis ce matin'})
        self.act('messages', 201, body='Nous regardons', wait=False)
        data = self.portal()
        self.assertEqual([(m['side'], m['body']) for m in data['messages']],
                         [('CLIENT', 'Accès impossible'), ('CLIENT', 'Toujours en panne\ndepuis ce matin'), ('EQUIPE', 'Nous regardons')])
        self.assertNotIn('sales', json.dumps(data))
        self.assertEqual({m['author'] for m in self.staff()['messages']}, {'client-a', 'sales'})

    def test_internal_notes_never_reach_the_portal(self):
        self.act('notes', 201, body=SECRET)
        other = self.s.session('ADMIN', 'chef')
        self.act('notes', 201, session=other, body='Autre ' + SECRET)
        self.act('', category='ACCES', priority='CRITIQUE')
        self.resolve(client_reply='Réglé')
        self.act('reopen', reason='Motif ' + SECRET)
        self.assertEqual([n['body'] for n in self.staff()['notes']], [SECRET, 'Autre ' + SECRET])
        for session in (self.client, self.other):
            for path in (PORTAL + '?kind=tickets', f'{PORTAL}?kind=tickets&q={SECRET}', f'{PORTAL}/tickets/{self.ticket}'):
                code, body = self.s.call('GET', path, session=session)
                self.assertIn(code, (200, 404))
                # The query is echoed nowhere, so the marker can only come from internal data.
                self.assertNotIn(SECRET.encode(), body)
        self.assertEqual(self.s.ok('GET', f'{PORTAL}?kind=tickets&q={SECRET}', session=self.client)['total'], 0)
        for text in ('CRITIQUE', 'ACCES', 'due_on', 'assignee', 'sales', 'chef'):
            self.assertNotIn(text, json.dumps(self.portal()))

    def test_portal_functions_never_query_notes_or_history_text(self):
        """Separation is in the queries: every statement run for a client is recorded."""
        self.act('notes', 201, body=SECRET)
        statements = []
        with self.s.db() as db:
            db.row_factory = sqlite3.Row
            db.set_trace_callback(statements.append)
            client_portal.records(db, self.a['organization'], 'tickets')
            support.portal_thread(db, self.a['organization'], self.ticket)
        self.assertGreater(len(statements), 1)
        for statement in statements:
            for internal in ('support_notes', 'resolution', 'feedback_note', 't.*', 'due_on', 'priority'):
                self.assertNotIn(internal, statement)

    def test_other_organisation_and_internal_tickets_do_not_exist(self):
        before = self.s.fingerprint()
        v = self.seen()
        for ticket, session in ((self.ticket, self.other), (self.a['ticket'], self.client), (self.b['ticket'], self.client), (ZERO, self.client)):
            self.portal(session=session, status=404, ticket=ticket)
            for action, payload in (('messages', {'body': 'x'}), ('reopen', {'version': v, 'reason': 'x'}), ('rating', {'version': v, 'csat': 5, 'comment': ''})):
                self.portal(action, payload, session, 404, ticket)
        self.portal(session=self.sales, status=403)
        self.assertEqual(self.s.fingerprint(), before)

    def test_unbound_or_disabled_client_is_refused(self):
        self.sql("DELETE FROM client_accounts WHERE account_id='client-a'")
        self.portal(status=403)
        self.portal('messages', {'body': 'x'}, status=403)

    def test_refused_bodies_write_nothing(self):
        before = self.s.fingerprint()
        v = self.seen()
        for value in ('', '  ', 'x' * 4001, 'a\x00b', None, 3, ['x']):
            self.portal('messages', {'body': value}, status=400)
            self.act('messages', 400, body=value, wait=False)
            self.act('notes', 400, body=value)
        self.portal('messages', {'body': 'x', 'side': 'EQUIPE'}, status=400)
        self.portal('messages', {'body': 'x', 'organization_id': self.b['organization']}, status=400)
        self.act('messages', 400, body='x', wait=1)
        self.act('messages', 409, body='x', wait=False, version=v + 1)
        self.act('messages', 404, ticket=ZERO, body='x', wait=False, version=1)
        self.act('messages', 409, ticket=self.a['ticket'], body='x', wait=False)
        self.assertEqual(self.s.fingerprint(), before)

    def test_client_cannot_fill_the_database(self):
        with patch.object(support, 'MAX_CLIENT_MESSAGES', 2):
            for status in (201, 201, 409):
                self.portal('messages', {'body': 'x'}, status=status)

    def test_nothing_written_is_ever_changed(self):
        tables = ('support_messages', 'support_notes', 'support_events')
        self.portal('messages', {'body': 'un'})
        self.act('notes', 201, body='deux')
        first = {t: self.sql(f'SELECT * FROM {t}') for t in tables}
        self.act('messages', 201, body='trois', wait=True)
        self.portal('messages', {'body': 'quatre'})
        self.resolve(client_reply='cinq')
        self.portal('rating', {'version': self.seen(), 'csat': 1, 'comment': ''})
        self.portal('reopen', {'version': self.seen(), 'reason': 'six'})
        for table, rows in first.items():
            self.assertEqual(self.sql(f'SELECT * FROM {table}')[:len(rows)], rows)

    def test_earlier_tickets_stay_readable(self):
        """Tickets written before this version: resolved with a single reply, and no support row at all."""
        ident = '11111111-1111-4111-8111-111111111111'
        self.sql("INSERT INTO customer_tickets(id,organization_id,title,priority,due_on,status,opened_on,closed_on,resolution,actor,version) "
                 "VALUES(?,?,'Ancien','NORMALE','2026-01-08','RESOLU','2026-01-01','2026-01-05','ANCIENNE NOTE','x',2)", ident, self.a['organization'])
        self.sql("INSERT INTO client_portal_tickets VALUES(?,'client-a','Demande ancienne')", ident)
        self.sql("INSERT INTO client_ticket_replies(ticket_id,reply,actor) VALUES(?,'Réponse ancienne','x')", ident)
        data = self.portal(ticket=ident)
        self.assertEqual([m['body'] for m in data['messages']], ['Demande ancienne', 'Réponse ancienne'])
        self.assertTrue(data['can_rate'])
        item = next(x for x in self.s.ok('GET', PORTAL + '?kind=tickets', session=self.client)['items'] if x['id'] == ident)
        self.assertEqual(item['reply'], 'Réponse ancienne')
        self.assertEqual(self.staff(ident)['ticket']['resolution'], 'ANCIENNE NOTE')
        self.portal('reopen', {'version': 2, 'reason': 'Revenu'}, ticket=ident)
        self.resolve(ticket=ident, resolution='NOUVELLE NOTE')
        history = json.dumps(self.staff(ident)['history'], ensure_ascii=False)
        self.assertIn('ANCIENNE NOTE', history)
        self.assertIn('NOUVELLE NOTE', history)


class StateTests(SupportCase):
    def test_only_the_planned_transitions_are_possible(self):
        for target in ('OUVERT', 'RESOLU', 'FERME', '', None, 1):
            self.act('', 400 if target not in support.STATES else 409, status=target)
        for target in ('EN_COURS', 'ATTENTE_CLIENT', 'EN_COURS'):
            self.act('', status=target)
            self.assertEqual(self.state(), target)
        self.act('reopen', 409, reason='Pas résolu')
        self.portal('reopen', {'version': self.seen(), 'reason': 'Pas résolu'}, status=409)
        self.resolve()
        for target in ('EN_COURS', 'ATTENTE_CLIENT', 'OUVERT'):
            self.act('', 409, status=target)
        self.resolve(409)
        self.act('messages', 409, body='x', wait=False)
        self.portal('messages', {'body': 'x'}, status=409)
        self.act('', 409, priority='HAUTE')
        self.act('notes', 201, body='Une note reste possible')

    def test_answers_move_the_ticket(self):
        self.act('messages', 201, body='On regarde', wait=False)
        self.assertEqual(self.state(), 'EN_COURS')
        self.act('messages', 201, body='Quel navigateur ?', wait=True)
        self.assertEqual(self.state(), 'ATTENTE_CLIENT')
        self.portal('messages', {'body': 'Firefox'})
        self.assertEqual(self.state(), 'EN_COURS')

    def test_client_and_team_reopen_with_a_reason(self):
        self.resolve()
        for reason in ('', ' ', None, 'x' * 1001):
            self.portal('reopen', {'version': self.seen(), 'reason': reason}, status=400)
            self.act('reopen', 400, reason=reason)
        self.portal('reopen', {'version': self.seen(), 'reason': 'Panne revenue'})
        row = self.staff()
        self.assertEqual((row['ticket']['status'], row['ticket']['closed_on'], row['ticket']['resolution']), ('OUVERT', None, SECRET))
        self.assertEqual(self.portal()['messages'][-1]['body'], 'Panne revenue')
        self.resolve()
        self.act('reopen', reason='Oubli interne')
        self.assertNotIn('Oubli interne', json.dumps(self.portal()))
        self.assertEqual([(e['side'], e['detail']) for e in self.staff()['history'] if e['action'] == 'ROUVERT'],
                         [('CLIENT', 'Panne revenue'), ('EQUIPE', 'Oubli interne')])

    def test_stale_versions_are_refused(self):
        v = self.version()
        self.portal('messages', {'body': 'Information importante'})
        for action, body in (('', dict(status='EN_COURS')), ('messages', dict(body='x', wait=False)),
                             ('resolve', dict(resolution='x', csat=None, nps=None, feedback_note=''))):
            self.act(action, 409, version=v, **body)
        self.assertEqual(self.state(), 'OUVERT')
        self.resolve()
        v = self.seen()
        self.portal('rating', {'version': v, 'csat': 3, 'comment': ''})
        self.portal('reopen', {'version': v, 'reason': 'x'}, status=409)

    def test_simultaneous_resolutions_keep_one(self):
        v, codes = self.version(), []

        def go():
            codes.append(self.s.call('POST', f'{CRM}/{self.ticket}/resolve',
                                     dict(version=v, resolution='R', csat=None, nps=None, feedback_note=''), self.sales)[0])
        threads = [threading.Thread(target=go) for _ in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(codes), [200] + [409] * 5)
        self.assertEqual(len([e for e in self.staff()['history'] if e['action'] == 'RESOLU']), 1)

    def test_read_only_roles_cannot_act(self):
        direction = self.s.session('DIRECTION')
        self.assertFalse(self.staff(session=direction)['can_write'])
        before = self.s.fingerprint()
        self.act('notes', 403, session=direction, body='x')
        self.act('', 403, session=direction, status='EN_COURS')
        self.assertEqual(self.s.fingerprint(), before)


class AssignmentAndDeadlineTests(SupportCase):
    def due(self, ticket=None):
        return self.staff(ticket)['ticket']['due_on']

    def after(self, days):
        return (TODAY + timedelta(days=days)).isoformat()

    def test_only_an_active_entitled_account_is_assigned(self):
        self.s.session('RH', 'rh')
        self.s.session('DIRECTION', 'dir')
        self.s.session('COMMERCIAL', 'parti')
        self.sql("UPDATE accounts SET enabled=0 WHERE id='parti'")
        self.assertEqual([x['id'] for x in self.staff()['assignees']], ['sales'])
        for account in ('rh', 'dir', 'parti', 'client-a', 'inconnu', None, 4):
            self.act('', 400, assignee_id=account)
        self.act('', assignee_id='sales')
        self.assertEqual((self.staff()['ticket']['assignee'], self.staff()['ticket']['assignee_active']), ('sales', True))
        self.assertEqual([x['id'] for x in self.s.ok('GET', CRM + '?mine=1', session=self.sales)['items']], [self.ticket])
        admin = self.s.session('ADMIN', 'chef')
        self.assertEqual(self.s.ok('GET', CRM + '?mine=1', session=admin)['total'], 0)
        self.sql("UPDATE accounts SET enabled=0 WHERE id='sales'")
        data = self.staff(session=admin)['ticket']
        self.assertEqual((data['assignee'], data['assignee_active']), ('sales', False))

    def test_an_assigned_account_is_archived_not_deleted(self):
        account = self.s.ok('POST', '/api/admin/accounts', dict(username='neuf', role='COMMERCIAL', consultant_id=''), status=201)['id']
        self.act('', assignee_id=account)
        self.s.ok('PATCH', '/api/admin/accounts/' + account, {'action': 'DISABLE'})
        self.s.ok('PATCH', '/api/admin/accounts/' + account, {'action': 'DELETE'}, status=409)

    def test_category_and_priority_belong_to_the_team(self):
        self.s.ok('POST', PORTAL, dict(title='T', description='D', priority='CRITIQUE'), self.client, 400)
        self.s.ok('PATCH', f'{CRM}/{self.ticket}', dict(version=1, priority='CRITIQUE'), self.client, 403)
        for change in (dict(category='X'), dict(priority='X'), dict(priority=None), {}, dict(due_on='2030-01-01'), dict(category='ACCES', foo=1)):
            self.act('', 400, **change)
        self.act('', category='ACCES', priority='HAUTE')
        ticket = self.staff()['ticket']
        self.assertEqual((ticket['category'], ticket['priority']), ('ACCES', 'HAUTE'))
        self.assertEqual([e['action'] for e in self.staff()['history']], ['OUVERT', 'CATEGORIE', 'PRIORITE'])

    def test_deadline_follows_the_priority(self):
        self.assertEqual(self.due(), self.after(7))
        for priority, days in (('CRITIQUE', 1), ('HAUTE', 3), ('BASSE', 14), ('NORMALE', 7)):
            self.act('', priority=priority)
            self.assertEqual(self.due(), self.after(days))
        with patch.dict(os.environ, DSIG_SUPPORT_DAYS='2,4,6,8'):
            self.act('', priority='CRITIQUE')
            self.assertEqual(self.due(), self.after(2))
            # An unchanged priority never moves the date.
            self.act('', priority='CRITIQUE', category='INCIDENT')
        self.assertEqual(self.due(), self.after(2))

    def test_an_agreed_date_is_kept_and_an_omitted_one_is_calculated(self):
        self.act('', ticket=self.a['ticket'], priority='CRITIQUE')
        self.assertEqual(self.due(self.a['ticket']), '2099-01-01')
        ticket = self.s.ok('POST', CRM, dict(organization_id=self.a['organization'], title='T', priority='HAUTE'), self.sales, 201)['id']
        self.assertEqual(self.due(ticket), self.after(3))

    def test_reopening_restarts_the_deadline(self):
        self.sql("UPDATE customer_tickets SET opened_on='2026-01-01',due_on='2026-01-08' WHERE id=?", self.ticket)
        self.assertTrue(self.staff()['ticket']['overdue'])
        self.assertEqual([x['id'] for x in self.s.ok('GET', CRM + '?status=RETARD', session=self.sales)['items']], [self.ticket])
        self.resolve()
        self.assertFalse(self.staff()['ticket']['overdue'])
        self.act('reopen', reason='Suite')
        self.assertEqual(self.due(), self.after(7))
        self.act('', priority='CRITIQUE')
        self.assertEqual(self.due(), self.after(1))

    def test_settings_are_checked_at_start_up(self):
        self.assertEqual(support.delays(), dict(CRITIQUE=1, HAUTE=3, NORMALE=7, BASSE=14))
        for value in ('1,2,3', '1,2,3,4,5', '0,1,2,3', '1,2,3,91', '3,2,1,1', 'a,b,c,d', '1, 2,3,4', '1;2;3;4', '-1,2,3,4'):
            with self.subTest(value=value), patch.dict(os.environ, DSIG_SUPPORT_DAYS=value):
                with self.assertRaises(ValueError):
                    support.delays()
                with patch('sys.argv', ['server.py']), self.assertRaises(SystemExit) as stopped:
                    server.main()
                self.assertIn('DSIG_SUPPORT_DAYS', str(stopped.exception))

    def test_waiting_and_running_tickets_count_as_open(self):
        self.act('', status='EN_COURS')
        self.sql("UPDATE customer_tickets SET due_on='2026-01-08' WHERE id=?", self.ticket)
        data = self.s.ok('GET', CRM, session=self.sales)
        account = next(a for a in data['accounts'] if a['company'] == 'Org sup-a')
        self.assertEqual((account['open'], account['overdue'], account['risk']), (2, 1, True))
        self.assertEqual(data['sla_by_priority']['NORMALE']['open'], 3)
        growth = self.s.ok('GET', '/api/admin/crm/customer-growth', session=self.sales)['accounts']
        self.assertEqual(next(a for a in growth if a['company'] == 'Org sup-a')['components']['support'], 0)


class AlertTests(SupportCase):
    def kinds(self, day=TODAY):
        with self.s.db() as db:
            return {x['kind'] for x in alerts.snapshot(db, day) if x['id'].startswith(self.ticket)}

    def active(self, kind, day=TODAY):
        with self.s.db() as db:
            notifications.run(db, day)
            return db.execute('SELECT id,entity_id FROM notifications WHERE active=1 AND kind=?', (kind,)).fetchall()

    def test_each_situation_has_its_alert(self):
        self.assertEqual(self.kinds(), {'TICKET'})
        self.act('messages', 201, body='Quel navigateur ?', wait=True)
        self.assertEqual(self.kinds(), set())
        self.portal('messages', {'body': 'Firefox ' + SECRET})
        self.assertEqual(self.kinds(), {'TICKET_MESSAGE'})
        self.assertEqual(self.kinds(TODAY + timedelta(days=8)), {'TICKET_MESSAGE', 'TICKET_RETARD'})
        self.resolve()
        self.assertEqual(self.kinds(TODAY + timedelta(days=8)), set())
        self.portal('reopen', {'version': self.seen(), 'reason': 'Revenu'})
        self.assertEqual(self.kinds(), {'TICKET_ROUVERT'})
        self.act('', status='EN_COURS')
        self.assertNotIn('TICKET_ROUVERT', self.kinds())

    def test_internal_tickets_are_late_too(self):
        self.sql("UPDATE customer_tickets SET due_on='2026-01-08' WHERE id=?", self.a['ticket'])
        self.assertEqual([r[1] for r in self.active('TICKET_RETARD')], [self.a['ticket']])

    def test_a_second_message_is_a_new_unread_notification(self):
        self.portal('messages', {'body': 'Un'})
        (first, _), = self.active('TICKET_MESSAGE')
        self.assertEqual(self.active('TICKET_MESSAGE')[0][0], first)
        self.s.ok('POST', '/api/admin/notifications', {'id': first}, self.sales)
        self.act('messages', 201, body='Réponse', wait=False)
        self.assertEqual(self.active('TICKET_MESSAGE'), [])
        self.portal('messages', {'body': 'Deux'})
        (second, _), = self.active('TICKET_MESSAGE')
        self.assertNotEqual(second, first)
        unread = self.s.ok('GET', '/api/admin/notifications?state=unread', session=self.sales)
        self.assertIn(second, [x['id'] for x in unread['items']])

    def test_alerts_carry_no_message_text(self):
        self.portal('messages', {'body': SECRET})
        self.active('TICKET_MESSAGE')
        self.assertNotIn(SECRET, repr(self.sql('SELECT * FROM notifications')))


class SatisfactionTests(SupportCase):
    def rate(self, csat, status=200, comment='', **extra):
        return self.portal('rating', dict(version=self.seen(), csat=csat, comment=comment) | extra, status=status)

    def scores(self):
        success = self.s.ok('GET', CRM, session=self.sales)['accounts']
        growth = self.s.ok('GET', '/api/admin/crm/customer-growth', session=self.sales)['accounts']
        pick = lambda rows: next(a for a in rows if a['company'] == 'Org sup-a')
        return pick(success)['csat_count'], pick(success)['csat_pct'], pick(growth)['csat_count'], pick(growth)['components'].get('csat')

    def test_one_rating_per_resolution_counted_once(self):
        self.rate(5, 409)
        self.resolve()
        for value in (0, 6, None, '5', True, 4.5):
            self.rate(value, 400)
        self.assertTrue(self.portal()['can_rate'])
        self.rate(2, comment='Trop long')
        self.assertEqual((self.portal()['can_rate'], self.portal()['rating']), (False, 2))
        self.rate(5, 409)
        self.assertEqual(self.scores(), (1, 0.0, 1, 0.0))
        self.portal('reopen', {'version': self.seen(), 'reason': 'Encore'})
        self.rate(5, 409)
        self.resolve()
        # Until the client rates the new resolution, the last answer given stands.
        self.assertEqual(self.scores(), (1, 0.0, 1, 0.0))
        self.rate(5)
        self.assertEqual(self.scores(), (1, 100.0, 1, 100.0))
        self.assertEqual([(r['csat'], r['comment']) for r in self.staff()['ratings']], [(2, 'Trop long'), (5, '')])

    def test_team_cannot_answer_for_a_portal_client(self):
        self.resolve(409, csat=5)
        self.resolve(409, nps=10)
        self.assertEqual(self.state(), 'OUVERT')
        self.resolve(ticket=self.a['ticket'], csat=4, nps=9)
        self.assertEqual(self.staff(self.a['ticket'])['ticket']['csat'], 4)

    def test_simultaneous_ratings_keep_one(self):
        self.resolve()
        payload, codes = dict(version=self.seen(), csat=4, comment=''), []
        threads = [threading.Thread(target=lambda: codes.append(self.s.call('POST', f'{PORTAL}/tickets/{self.ticket}/rating', payload, self.client)[0])) for _ in range(5)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(codes), [200] + [409] * 4)
        self.assertEqual(self.scores()[0], 1)


if __name__ == '__main__':
    unittest.main()
