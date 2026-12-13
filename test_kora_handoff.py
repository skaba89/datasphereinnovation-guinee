"""Kora handoff: prepared, approved by someone else, frozen and signed, then reconciled. Nothing is transmitted."""
import hashlib
import hmac
import json
import os
import threading
import unittest
from unittest.mock import patch

import kora_handoff
from test_business_routes import BusinessServer

ROUTE = '/api/admin/billing/kora-batches'
KEY = 'ab' * 32


class KoraHandoffTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        env = patch.dict(os.environ, {'DSIG_KORA_SIGNING_KEY': KEY})
        env.start()
        self.addCleanup(env.stop)
        self.o = self.s.chain('kora')  # receivable of 400 EUR
        self.author = self.s.session('COMPTABLE', 'author')
        self.reviewer = self.s.session('ADMIN', 'reviewer')

    def prepare(self, session=None, status=201):
        return self.s.ok('POST', ROUTE, {'action': 'PREPARER'}, session or self.author, status)

    def decide(self, batch, session=None, status=201, decision='APPROUVE'):
        return self.s.ok('POST', f'{ROUTE}/{batch}/decision', {'decision': decision, 'reason': 'Contrôle fictif'},
                         session or self.reviewer, status)

    def listed(self):
        return self.s.ok('GET', ROUTE, session=self.author)

    def approved(self):
        batch = self.prepare()['id']
        self.decide(batch)
        code, body = self.s.call('GET', f'{ROUTE}/{batch}/file', session=self.author)
        self.assertEqual(code, 200)
        return batch, body

    def receipt(self, envelope, **extra):
        rows = [{k: r[k] for k in ('source_id', 'currency', 'amount', 'balance')} for r in envelope['export']['items']]
        return dict(schema_version=1, source='KORA', correlation_id=envelope['correlation_id'],
                    sha256=envelope['export']['sha256'], items=rows) | extra

    def test_full_journey_is_signed_and_never_transmitted(self):
        batch, body = self.approved()
        envelope = json.loads(body)
        self.assertEqual((envelope['correlation_id'], envelope['approved_by'], envelope['prepared_by']), (batch, 'reviewer', 'author'))
        self.assertFalse(envelope['export']['transfer_executed'] or envelope['export']['import_authorized'])
        signature = envelope.pop('signature')
        raw = json.dumps(envelope, sort_keys=True, separators=(',', ':')).encode()
        self.assertEqual(signature, hmac.new(bytes.fromhex(KEY), b'DSIG-KORA-HANDOFF-V1\n' + raw, hashlib.sha256).hexdigest())
        self.assertNotIn(KEY.encode(), body)
        item, = self.listed()['items']
        self.assertEqual((item['state'], item['transfer_executed']), ('APPROUVE', False))
        with self.s.db() as db:
            actions = [r[0] for r in db.execute("SELECT action FROM access_events WHERE resource=? ORDER BY id", (batch,))]
        self.assertEqual(actions, ['KORA_LOT_PREPARE', 'KORA_LOT_APPROUVE', 'KORA_LOT_TELECHARGE'])

    def test_same_content_is_the_same_batch(self):
        first = self.prepare()
        self.assertEqual(self.prepare(self.reviewer, 200)['id'], first['id'])
        self.decide(first['id'], decision='REJETE')
        self.assertNotEqual(self.prepare()['id'], first['id'])

    def test_author_cannot_approve_and_shared_key_cannot_act(self):
        batch = self.prepare()['id']
        self.decide(batch, self.author, 409)
        self.assertEqual(self.s.call('POST', f'{ROUTE}/{batch}/decision', {'decision': 'APPROUVE', 'reason': 'R'}, admin=True)[0], 403)
        self.assertEqual(self.s.call('POST', ROUTE, {'action': 'PREPARER'}, admin=True)[0], 403)

    def test_missing_or_weak_key_refuses_approval(self):
        batch = self.prepare()['id']
        for value in ('', 'short', 'z' * 64, 'ab' * 31, '00' * 32):
            with patch.dict(os.environ, {'DSIG_KORA_SIGNING_KEY': value}):
                self.assertIn('signature', self.decide(batch, status=503)['error'])
                self.assertFalse(self.listed()['signing_ready'])
        self.decide(batch)

    def test_changed_receivables_need_a_new_batch(self):
        batch = self.prepare()['id']
        self.s.ok('POST', '/api/admin/billing/payments', dict(invoice_id=self.o['invoice'], reference='P', amount='100', paid_date='2020-02-15'), status=201)
        self.assertFalse(self.listed()['items'][0]['current'])
        self.decide(batch, status=409)
        self.assertNotEqual(self.prepare()['id'], batch)

    def test_approved_file_stays_frozen_and_tampering_is_refused(self):
        batch, body = self.approved()
        self.s.ok('POST', '/api/admin/billing/payments', dict(invoice_id=self.o['invoice'], reference='P', amount='100', paid_date='2020-02-15'), status=201)
        self.assertEqual(self.s.call('GET', f'{ROUTE}/{batch}/file', session=self.author)[1], body)
        with self.s.db() as db, db:
            db.execute("UPDATE kora_batches SET envelope=replace(envelope,'\"400\"','\"900\"')")
        self.assertEqual(self.s.call('GET', f'{ROUTE}/{batch}/file', session=self.author)[0], 409)

    def test_file_requires_approval_and_finance_role(self):
        batch = self.prepare()['id']
        self.assertEqual(self.s.call('GET', f'{ROUTE}/{batch}/file', session=self.author)[0], 409)
        self.assertEqual(self.s.call('GET', f'{ROUTE}/{batch}/file', session=self.s.session('DIRECTION'))[0], 403)

    def test_receipt_lists_every_gap(self):
        batch, body = self.approved()
        envelope = json.loads(body)
        path = f'{ROUTE}/{batch}/receipt'
        good = self.s.ok('POST', path, self.receipt(envelope), self.author, 201)
        self.assertEqual((good['result'], good['gaps']), ('CONFORME', []))
        self.assertEqual(self.s.ok('POST', path, self.receipt(envelope), self.author, 200)['id'], good['id'])
        row = self.receipt(envelope)['items'][0]
        other = '00000000-0000-4000-8000-000000000009'
        bad = self.s.ok('POST', path, self.receipt(envelope, sha256='0' * 64, items=[row | {'amount': '401', 'balance': '1', 'currency': 'GNF'},
                                                                                  row | {'source_id': other}]), self.author, 201)
        self.assertEqual((bad['result'], [g['kind'] for g in bad['gaps']]), ('ECARTS', ['EMPREINTE', 'DEVISE', 'MONTANT', 'SOLDE', 'INCONNU']))
        missing = self.s.ok('POST', path, self.receipt(envelope, items=[]), self.author, 201)
        self.assertEqual([g['kind'] for g in missing['gaps']], ['MANQUANT'])
        self.assertEqual([r['result'] for r in self.listed()['items'][0]['receipts']], ['ECARTS', 'ECARTS', 'CONFORME'])

    def test_receipt_bounds(self):
        batch, body = self.approved()
        envelope, path = json.loads(body), f'{ROUTE}/{batch}/receipt'
        row = self.receipt(envelope)['items'][0]
        for bad in (self.receipt(envelope, source='X'), self.receipt(envelope, items=[row, row]), self.receipt(envelope, extra=1),
                    self.receipt(envelope, items=[row | {'amount': 'NaN'}]), self.receipt(envelope, items=[1])):
            self.s.ok('POST', path, bad, self.author, 400)
        self.s.ok('POST', path, self.receipt(envelope, correlation_id='00000000-0000-4000-8000-000000000009'), self.author, 409)

    def test_concurrent_preparations_create_one_batch(self):
        codes = []
        threads = [threading.Thread(target=lambda: codes.append(self.s.call('POST', ROUTE, {'action': 'PREPARER'}, self.author)[0])) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(codes), [200, 200, 200, 201])

    def test_empty_ledger(self):
        with self.s.db() as db, db:
            db.execute('DELETE FROM invoices')
        self.prepare(status=409)


if __name__ == '__main__':
    unittest.main()
