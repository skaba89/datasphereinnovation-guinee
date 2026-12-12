"""Client tickets: staff are alerted, the client reads the reply written for them and never the internal note."""
import unittest
from datetime import date

import alerts
import notifications
from test_business_routes import BusinessServer

PORTAL = '/api/admin/client-portal'
CRM = '/api/admin/crm/customer-success'


class ClientTicketReplyTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.a, b = self.s.chain('t-a'), self.s.chain('t-b')
        self.client = self.s.session('CLIENT', 'client-a', organization=self.a['organization'])
        self.other = self.s.session('CLIENT', 'client-b', organization=b['organization'])
        self.sales = self.s.session('COMMERCIAL')
        self.ticket = self.s.ok('POST', PORTAL, dict(title='Panne', description='Accès impossible'), self.client, 201)['id']

    def resolve(self, ticket, status=200, **extra):
        return self.s.ok('POST', f'{CRM}/{ticket}/resolve', dict(version=1, resolution='NOTE INTERNE', csat=None, nps=None, feedback_note='RETOUR INTERNE') | extra, self.sales, status)

    def tickets(self, session):
        return self.s.ok('GET', PORTAL + '?kind=tickets', session=session)['items']

    def alerts(self):
        with self.s.db() as db:
            return [x['id'] for x in alerts.snapshot(db, date.today(), 7) if x['kind'] == 'TICKET']

    def test_client_reads_the_reply_only(self):
        self.assertEqual(self.tickets(self.client)[0]['reply'], '')
        self.resolve(self.ticket, client_reply='Accès rétabli')
        item, = self.tickets(self.client)
        self.assertEqual((item['status'], item['reply']), ('RESOLU', 'Accès rétabli'))
        self.assertNotIn('INTERNE', str(item))
        self.assertEqual(self.tickets(self.other), [])
        staff = next(x for x in self.s.ok('GET', CRM, session=self.sales)['items'] if x['id'] == self.ticket)
        self.assertEqual((staff['client_reply'], staff['resolution']), ('Accès rétabli', 'NOTE INTERNE'))
        with self.s.db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM access_events WHERE action='TICKET_REPONSE_CLIENT' AND resource=?", (self.ticket,)).fetchone()[0], 1)

    def test_without_reply_the_internal_note_stays_internal(self):
        self.resolve(self.ticket)
        item, = self.tickets(self.client)
        self.assertEqual((item['status'], item['reply']), ('RESOLU', ''))
        self.assertNotIn('INTERNE', str(item))

    def test_refused_replies_change_nothing(self):
        for value in ('', ' ', 'x' * 1001, None, 4):
            self.resolve(self.ticket, 400, client_reply=value)
        self.resolve(self.a['ticket'], 409, client_reply='Ticket interne')
        self.assertEqual(self.tickets(self.client)[0]['status'], 'OUVERT')
        with self.s.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM client_ticket_replies').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT status FROM customer_tickets WHERE id=?', (self.a['ticket'],)).fetchone()[0], 'OUVERT')

    def test_open_client_ticket_raises_one_alert_until_resolved(self):
        self.assertEqual(self.alerts(), [self.ticket])

        def active():
            with self.s.db() as db:
                notifications.run(db, date.today())
                return [tuple(r) for r in db.execute("SELECT entity_id,active FROM notifications WHERE kind='TICKET'")]
        self.assertEqual(active(), [(self.ticket, 1)])
        self.assertEqual(active(), [(self.ticket, 1)])
        self.resolve(self.ticket, client_reply='Réglé')
        self.assertEqual(self.alerts(), [])
        self.assertEqual(active(), [(self.ticket, 0)])


if __name__ == '__main__':
    unittest.main()
