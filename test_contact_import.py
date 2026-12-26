"""Public contact -> CRM transfer: idempotence, interruption, authenticity, isolation of outcomes."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

import contact_import
import contact_service
import retention
import server

VALUES = {'nom': 'Awa Fictive', 'org': 'Org fictive', 'email': 'awa@example.invalid', 'telephone': '+224 620 00 00 00',
          'besoin': 'Demande de devis', 'solution': '', 'message': 'Besoin fictif'}


class ContactImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store_key, self.transfer_key = Fernet.generate_key().decode(), Fernet.generate_key().decode()
        for patcher in (patch.dict(os.environ, {'DSIG_CONTACT_DB': str(Path(tmp.name) / 'contact.sqlite3'),
                                                'DSIG_CONTACT_KEY': self.store_key, 'DSIG_CONTACT_TRANSFER_KEY': self.transfer_key}),
                        patch.object(server, 'DB', Path(tmp.name) / 'crm.sqlite3')):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.transfer = Fernet(self.transfer_key.encode())

    def receive(self, **changes):
        return contact_service.store(VALUES | changes, 'fr', Fernet(self.store_key.encode()))[0]

    def run_main(self, module, argv, stdin=''):
        out, err = io.StringIO(), io.StringIO()
        with patch('sys.stdin', io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
            module.main(argv)
        return out.getvalue(), err.getvalue()

    def export(self):
        return self.run_main(contact_service, ['--export-crm'])[0]

    def crm(self, sql, args=()):
        db = server.connect()
        try:
            return db.execute(sql, args).fetchall()
        finally:
            db.close()

    def states(self):
        with contact_service.connect() as db:
            return dict(db.execute('SELECT request_id,state FROM contact_transfers'))

    def metrics(self):
        return json.loads(self.run_main(contact_service, ['--metrics'])[0])

    def test_round_trip_creates_one_assignable_prospect(self):
        rid = self.receive()
        bundle = self.export()
        for secret in ('awa@example.invalid', 'Awa Fictive', rid):
            self.assertNotIn(secret, bundle)
        self.assertEqual(self.states(), {rid: 'EXPORTED'})
        receipt, summary = self.run_main(contact_import, ['--apply'], bundle)
        self.assertEqual(json.loads(summary), {'applied': True, 'IMPORTED': 1, 'ALREADY_IMPORTED': 0, 'REJECTED': 0})
        self.assertEqual(self.states(), {rid: 'EXPORTED'})  # nothing is transferred until the receipt is confirmed
        out, _ = self.run_main(contact_service, ['--confirm-crm'], receipt)
        self.assertEqual(json.loads(out), {'transferred': 1, 'already_confirmed': 0, 'rejected': 0})
        self.assertEqual(self.states(), {rid: 'TRANSFERRED'})
        self.assertEqual(self.crm('SELECT id,nom,telephone,status,language FROM requests'), [(rid, 'Awa Fictive', '+224 620 00 00 00', 'NOUVELLE', 'fr')])
        self.assertEqual(self.crm('SELECT status FROM opportunities'), [('PROSPECT',)])
        self.assertEqual(self.crm("SELECT actor,resource FROM access_events WHERE action='DEMANDE_IMPORTEE'"), [(contact_import.ACTOR, rid)])
        self.assertEqual(self.crm('SELECT count(*) FROM contact_mail'), [(0,)])  # no notification queued

    def test_visitor_language_reaches_the_crm(self):
        rid = contact_service.store(VALUES | {'email': 'carla@example.invalid'}, 'en', Fernet(self.store_key.encode()))[0]
        self.run_main(contact_import, ['--apply'], self.export())
        self.assertEqual(self.crm('SELECT language FROM requests WHERE id=?', (rid,)), [('en',)])

    def test_unknown_language_is_rejected_by_the_crm(self):
        rid = contact_service.store(VALUES, 'de', Fernet(self.store_key.encode()))[0]  # the public form refuses it; the CRM checks again
        _, summary = self.run_main(contact_import, ['--apply'], self.export())
        self.assertEqual(json.loads(summary)['REJECTED'], 1)
        self.assertEqual(self.crm('SELECT count(*) FROM requests WHERE id=?', (rid,)), [(0,)])

    def test_reception_date_drives_the_follow_up(self):
        rid = self.receive()
        with contact_service.connect() as db:
            db.execute("UPDATE contact_requests SET created_at='2026-11-20 09:30:00' WHERE id=?", (rid,))
        self.run_main(contact_import, ['--apply'], self.export())
        self.assertEqual(self.crm('SELECT r.created_at,w.due_date FROM requests r JOIN request_workflow w ON w.request_id=r.id'),
                         [('2026-11-20 09:30:00', '2026-11-22')])

    def test_replay_and_lost_receipt_do_not_duplicate(self):
        rid = self.receive()
        bundle = self.export()
        self.run_main(contact_import, ['--apply'], bundle)
        self.run_main(contact_import, ['--apply'], bundle)
        receipt, summary = self.run_main(contact_import, ['--apply'], self.export())  # receipt lost: export again
        self.assertEqual(json.loads(summary)['ALREADY_IMPORTED'], 1)
        for expected in ({'transferred': 1, 'already_confirmed': 0, 'rejected': 0}, {'transferred': 0, 'already_confirmed': 1, 'rejected': 0}):
            self.assertEqual(json.loads(self.run_main(contact_service, ['--confirm-crm'], receipt)[0]), expected)
        self.assertEqual(self.crm('SELECT count(*) FROM requests'), [(1,)])
        self.assertEqual(self.crm('SELECT count(*) FROM opportunities'), [(1,)])
        self.assertEqual(contact_import.read_bundle(self.export().encode(), self.transfer), [])
        self.assertEqual(self.states(), {rid: 'TRANSFERRED'})

    def test_interrupted_import_resumes(self):
        self.receive()
        self.receive(email='second@example.invalid')
        bundle = self.export()
        original, calls = contact_import.lead_automation.on_request, []

        def crash(*args):
            calls.append(1)
            if len(calls) == 2:
                raise KeyboardInterrupt
            return original(*args)
        with patch.object(contact_import.lead_automation, 'on_request', crash), self.assertRaises(KeyboardInterrupt):
            self.run_main(contact_import, ['--apply'], bundle)
        self.assertEqual(self.crm('SELECT count(*) FROM requests'), [(1,)])  # the interrupted request left nothing behind
        self.assertEqual(self.crm('SELECT count(*) FROM opportunities'), [(1,)])
        _, summary = self.run_main(contact_import, ['--apply'], bundle)
        self.assertEqual(json.loads(summary), {'applied': True, 'IMPORTED': 1, 'ALREADY_IMPORTED': 1, 'REJECTED': 0})

    def test_validation_run_writes_nothing_and_gives_no_receipt(self):
        self.receive()
        out, summary = self.run_main(contact_import, [], self.export())
        self.assertEqual(out, '')
        self.assertEqual(json.loads(summary)['IMPORTED'], 1)
        self.assertEqual(self.crm('SELECT count(*) FROM requests'), [(0,)])
        self.assertEqual(self.crm('SELECT count(*) FROM opportunities'), [(0,)])

    def test_forged_expired_or_reflected_messages_are_refused(self):
        self.receive()
        bundle = self.export().encode()
        with self.assertRaises(ValueError):
            contact_import.read_bundle(bundle, Fernet(Fernet.generate_key()))
        with self.assertRaises(ValueError):
            contact_service.confirm_crm(bundle, self.transfer)  # a bundle is not a receipt
        old = self.transfer.encrypt_at_time(b'{"kind":"dsig-contact-bundle/1","items":[]}', 1)
        with self.assertRaises(ValueError):
            contact_import.read_bundle(old, self.transfer)
        unknown = self.transfer.encrypt(json.dumps({'kind': contact_import.RECEIPT, 'results': {'never-exported': 'IMPORTED'}}).encode())
        with self.assertRaises(ValueError):
            contact_service.confirm_crm(unknown, self.transfer)
        self.assertEqual(self.metrics()['crm_transfer']['transferred'], 0)

    def test_invalid_item_is_rejected_without_blocking_others(self):
        good, bad = self.receive(), self.receive(email='second@example.invalid')
        items = contact_import.read_bundle(self.export().encode(), self.transfer)
        for item in items:
            if item['id'] == bad:
                item['besoin'] = 'Candidature spontanée'
        results = contact_import.import_items(server.connect, items, apply=True)
        self.assertEqual(results, {good: 'IMPORTED', bad: 'REJECTED'})
        receipt = self.transfer.encrypt(json.dumps({'kind': contact_import.RECEIPT, 'results': results}).encode())
        contact_service.confirm_crm(receipt, self.transfer)
        self.assertEqual(self.states(), {good: 'TRANSFERRED', bad: 'REJECTED'})
        self.assertEqual([item['id'] for item in contact_import.read_bundle(self.export().encode(), self.transfer)], [bad])

    def test_reference_collision_never_overwrites(self):
        rid = self.receive()
        items = contact_import.read_bundle(self.export().encode(), self.transfer)
        contact_import.import_items(server.connect, items, apply=True)
        self.assertEqual(contact_import.import_items(server.connect, [items[0] | {'message': 'Autre'}], apply=True), {rid: 'REJECTED'})
        self.assertEqual(self.crm('SELECT message FROM requests'), [('Besoin fictif',)])

    def test_erased_data_is_neither_exported_nor_restored(self):
        rid = self.receive()
        bundle = self.export()
        self.run_main(contact_import, ['--apply'], bundle)
        db = server.connect()
        with db:
            retention.anonymize(db, rid, 'test', 'test')
        db.close()
        self.run_main(contact_import, ['--apply'], bundle)
        self.assertEqual(self.crm('SELECT email,message FROM requests'), [('', retention.ERASED)])
        _, warning = self.run_main(contact_service, ['--erase', rid])
        self.assertIn('CRM', warning)
        self.assertEqual(contact_import.read_bundle(self.export().encode(), self.transfer), [])

    def test_keys_are_required_and_distinct(self):
        with patch.dict(os.environ, {'DSIG_CONTACT_TRANSFER_KEY': ''}):
            for cipher in (contact_service.transfer_cipher, contact_import.transfer_cipher):
                self.assertRaises(SystemExit, cipher)
        with patch.dict(os.environ, {'DSIG_CONTACT_TRANSFER_KEY': self.store_key}):
            self.assertRaises(SystemExit, contact_service.transfer_cipher)

    def test_contracts_match(self):
        # The contact image ships without CRM code, so the two sides declare the contract separately.
        for name in ('BUNDLE', 'RECEIPT', 'TRANSFER_TTL'):
            self.assertEqual(getattr(contact_service, name), getattr(contact_import, name))

    def test_metrics_keep_the_stages_distinct_and_anonymous(self):
        self.receive()
        self.receive(email='second@example.invalid')
        contact_service.notify({'recipients': ['equipe@example.invalid']}, lambda *a: 'p1', limit=1)
        with contact_service.connect() as db:
            before = db.total_changes
            result = contact_service.metrics(db)
            self.assertEqual(db.total_changes, before)
        self.assertEqual(result['recorded'], 2)
        self.assertEqual(result['notification'], {'pending': 1, 'accepted_by_provider': 1, 'failed': 0, 'delivered': None})
        self.assertEqual(result['crm_transfer'], {'awaiting_receipt': 0, 'transferred': 0, 'rejected': 0, 'never_exported': 2})
        self.assertIsNone(result['qualified_by_sales'])
        self.assertIsNone(result['visitor_conversion'])
        self.assertNotIn('example.invalid', json.dumps(result))


if __name__ == '__main__':
    unittest.main()
