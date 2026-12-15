"""V365 contact page -> real contact service -> encrypted bundle -> DSIG CRM, in a real browser (fictitious data only).

The website, the contact service and the CRM run with throwaway keys and databases, deleted at the end.
The public service and the CRM share no network, database or key: the transfer is the operator procedure of
CONTACT_SERVICE_V174.md (--export-crm, contact_import.py --apply, --confirm-crm). No email provider is contacted.
"""
import io
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from cryptography.fernet import Fernet
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from preview_public_contact import CollectionRehearsal  # noqa: E402
import contact_import  # noqa: E402
import contact_service  # noqa: E402
import server  # noqa: E402

PEOPLE = {
    'fr': ('contact.html', 'Awa Fictive', 'Organisation fictive', 'awa@example.invalid', 'Partenariat', 'a bien été reçue'),
    'en': ('contact-us.html', 'Sam Fictive', 'Fictitious company', 'sam@example.invalid', 'Formation', 'has been received'),
}


class CollectionContactToCrmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = CollectionRehearsal()
        cls.crm_dir = tempfile.TemporaryDirectory()
        cls.patches = [patch.dict(os.environ, {'DSIG_CONTACT_TRANSFER_KEY': Fernet.generate_key().decode()}),
                       patch.object(server, 'DB', pathlib.Path(cls.crm_dir.name) / 'crm.sqlite3')]
        for patcher in cls.patches:
            patcher.start()
        threading.Thread(target=cls.site.http.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=os.environ.get('DSIG_CHROMIUM') or None)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.site.http.shutdown()
        cls.site.close()
        for patcher in reversed(cls.patches):
            patcher.stop()
        cls.crm_dir.cleanup()

    def run_main(self, module, argv, stdin=''):
        out, err = io.StringIO(), io.StringIO()
        with patch('sys.stdin', io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
            module.main(argv)
        return out.getvalue(), err.getvalue()

    def crm(self, sql, args=()):
        db = server.connect()
        try:
            return db.execute(sql, args).fetchall()
        finally:
            db.close()

    def submit(self, lang, width):
        path, nom, org, email, need, received = PEOPLE[lang]
        context = self.browser.new_context(viewport={'width': width, 'height': 900})
        self.addCleanup(context.close)
        page = context.new_page()
        errors = []
        # Loopback only: anything else would be a leak.
        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(self.site.url) else route.abort())
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('console', lambda message: errors.append(message.text) if 'Content Security Policy' in message.text else None)
        page.goto(self.site.url + path)
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
        page.locator('[name=nom]').fill(nom)
        page.locator('[name=org]').fill(org)
        page.locator('[name=email]').fill(email)
        page.locator('[name=besoin]').select_option(need)
        page.locator('[name=solution]').fill('Logiciel métier')
        page.locator('[name=message]').fill('Besoin fictif de recette, ' + lang)
        page.locator('[name=consent]').check()
        page.locator('#request [type=submit]').click()
        expect(page.locator('#request-status')).to_contain_text(received)
        reference = page.locator('#request-status').inner_text()
        self.assertEqual(errors, [])
        return reference

    def test_form_requests_reach_the_crm_once(self):
        refs = {'fr': self.submit('fr', 390), 'en': self.submit('en', 1440)}

        # 1. Stored by the real contact service, encrypted, and announced to the (test) mailbox.
        with contact_service.connect() as db:
            ids = [row[0] for row in db.execute('SELECT id FROM contact_requests ORDER BY created_at')]
        self.assertEqual(len(ids), 2)
        for lang, rid in zip(('fr', 'en'), ids):
            self.assertIn(rid, refs[lang], 'the visitor sees the reference kept by the service')
        self.site.notify()
        self.assertEqual(len(self.site.mailbox), 2)

        # 2. Operator transfer: encrypted bundle (no personal data in clear), CRM import, receipt back.
        bundle = self.run_main(contact_service, ['--export-crm'])[0]
        for secret in ('awa@example.invalid', 'Awa Fictive', 'sam@example.invalid', *ids):
            self.assertNotIn(secret, bundle)
        receipt, summary = self.run_main(contact_import, ['--apply'], bundle)
        # The test server thread also logs to stderr: keep the import's own JSON summary line.
        summary = [line for line in summary.splitlines() if line.startswith('{')][-1]
        self.assertEqual(json.loads(summary), {'applied': True, 'IMPORTED': 2, 'ALREADY_IMPORTED': 0, 'REJECTED': 0})
        confirmed = json.loads(self.run_main(contact_service, ['--confirm-crm'], receipt)[0])
        self.assertEqual(confirmed, {'transferred': 2, 'already_confirmed': 0, 'rejected': 0})

        # 3. In the CRM: one request and one prospect per form, with what the visitor typed; no email queued.
        rows = {row[0]: row[1:] for row in self.crm('SELECT id,nom,email,besoin,solution,status FROM requests')}
        self.assertEqual(rows[ids[0]], ('Awa Fictive', 'awa@example.invalid', 'Partenariat', 'Logiciel métier', 'NOUVELLE'))
        self.assertEqual(rows[ids[1]], ('Sam Fictive', 'sam@example.invalid', 'Formation', 'Logiciel métier', 'NOUVELLE'))
        self.assertEqual(self.crm('SELECT status FROM opportunities'), [('PROSPECT',), ('PROSPECT',)])
        self.assertEqual(self.crm('SELECT count(*) FROM contact_mail'), [(0,)])

        # 4. Replaying the same bundle creates nothing new.
        self.run_main(contact_import, ['--apply'], bundle)
        self.assertEqual(self.crm('SELECT count(*) FROM requests'), [(2,)])
        self.assertEqual(self.crm('SELECT count(*) FROM opportunities'), [(2,)])


if __name__ == '__main__':
    unittest.main()
