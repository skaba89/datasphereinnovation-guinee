"""Public contact journey in a real browser, against the real contact service code (fictitious data only)."""
import json
import os
import pathlib
import sys
import threading
import unittest
from cryptography.fernet import Fernet
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import preview_public_contact  # noqa: E402
import contact_service  # noqa: E402


class PublicContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = preview_public_contact.Rehearsal()
        threading.Thread(target=cls.site.http.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.site.http.shutdown()
        cls.site.close()

    def setUp(self):
        contact_service.LIMITER = contact_service.RateLimiter()
        with contact_service.connect() as db:
            for table in ('contact_requests', 'contact_notifications', 'contact_audit'):
                db.execute('DELETE FROM ' + table)
        self.site.mailbox.clear()
        self.errors, self.posts = [], []

    def open(self, path, width=1280, **options):
        page = self.browser.new_context(viewport={'width': width, 'height': 800}, **options).new_page()
        # Loopback only: anything else would be a leak.
        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(self.site.url) else route.abort())
        page.on('pageerror', lambda error: self.errors.append(str(error)))
        page.on('console', lambda message: self.errors.append(message.text) if 'Content Security Policy' in message.text else None)
        page.on('request', lambda request: self.posts.append(request.url) if request.method == 'POST' else None)
        page.goto(self.site.url + path)
        return page

    def fill(self, page, message='Besoin fictif'):
        page.locator('[name=nom]').fill('Awa Fictive')
        page.locator('[name=org]').fill('Organisation fictive')
        page.locator('[name=email]').fill('awa@example.invalid')
        page.locator('[name=message]').fill(message)
        page.locator('[name=consent]').check()

    def stored(self):
        with contact_service.connect() as db:
            ids = [row[0] for row in db.execute('SELECT id FROM contact_requests')]
        return [contact_service.show(rid, Fernet(os.environ['DSIG_CONTACT_KEY'].encode())) for rid in ids]

    def test_quote_and_demo_are_prefilled_stored_and_acknowledged(self):
        for path, button, need, subject, received, width in (
                ('offres-saas.html', 'Demander un devis', 'Demande de devis', 'Solutions SaaS et applications métiers', 'est enregistrée', 375),
                ('offres-saas.html', 'Demander une démonstration', 'Demande de démonstration', 'Solutions SaaS et applications métiers', 'est enregistrée', 1280),
                ('offers-saas.html', 'Request a demonstration', 'Demande de démonstration', None, 'has been recorded', 375)):
            with self.subTest(path=path, button=button, width=width):
                self.setUp()
                page = self.open(path, width)
                self.assertGreater(page.locator('a[href^="mailto:contact@dsig-consulting.com?subject="]').count(), 0)
                page.get_by_role('link', name=button, exact=True).click()
                expect(page.locator('#request')).to_be_in_viewport()
                self.assertEqual(page.locator('[name=besoin]').input_value(), need)
                prefilled = page.locator('[name=solution]').input_value()
                self.assertTrue(prefilled if subject is None else prefilled == subject)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                self.assertEqual(page.locator('input[type=file], input[type=tel], [name=telephone]').count(), 0)
                self.fill(page)
                page.locator('#request [type=submit]').click()
                expect(page.locator('#request-status')).to_contain_text(received)
                request, = self.stored()
                self.assertNotIn(request['id'], page.locator('#request-status').inner_text())  # never shown to the visitor
                self.assertEqual((request['besoin'], request['solution'], request['org']), (need, prefilled, 'Organisation fictive'))
                self.assertEqual(request['telephone'], '')
                # Test mailbox: one internal notification, without personal data. No CRM transfer.
                self.assertEqual(self.site.notify(), {'sent': 1, 'retry': 0, 'failed': 0})
                self.assertNotIn(request['id'], self.site.mailbox[0]['text'])  # owner: no UUID in the alert (21/12/2026)
                self.assertNotIn('awa@example.invalid', json.dumps(self.site.mailbox))
                with contact_service.connect() as db:
                    self.assertEqual(db.execute('SELECT count(*) FROM contact_transfers').fetchone()[0], 0)
                self.assertEqual(self.errors, [])
                page.context.close()

    def test_double_click_sends_once(self):
        page = self.open('?offre=saas&demande=devis#request')
        self.assertEqual(page.locator('#request-unavailable').count(), 0)
        self.fill(page)
        page.locator('#request [type=submit]').dblclick()
        expect(page.locator('#request-status')).to_contain_text('Votre demande est enregistrée. Nous vous répondrons')
        self.assertEqual((len(self.posts), len(self.stored())), (1, 1))

    def test_keyboard_only(self):
        page = self.open('?offre=saas&demande=devis#request')
        page.locator('[name=nom]').focus()
        for value in ('Awa Fictive', 'Organisation fictive', 'awa@example.invalid', None, None, 'Besoin fictif'):
            if value:
                page.keyboard.type(value)
            page.keyboard.press('Tab')
        self.assertEqual(page.evaluate('document.activeElement.tagName'), 'A')  # privacy notice
        page.keyboard.press('Tab')
        page.keyboard.press('Space')
        page.keyboard.press('Tab')
        page.keyboard.press('Enter')
        expect(page.locator('#request-status')).to_contain_text('Votre demande est enregistrée. Nous vous répondrons')
        self.assertEqual(page.evaluate('document.activeElement.id'), 'request-status')
        self.assertEqual(self.stored()[0]['solution'], 'Solutions SaaS et applications métiers')

    def test_failures_never_look_like_a_receipt_and_keep_the_message(self):
        cases = {'refused': {'status': 503, 'json': {'error': 'fermé'}}, 'unexpected': {'status': 200, 'json': {'ok': True}},
                 'not json': {'status': 201, 'body': 'ok'}, 'offline': None}
        for name, answer in cases.items():
            with self.subTest(name):
                page = self.open('?offre=saas&demande=devis#request')
                page.route('**/api/contact', lambda route: route.fulfill(**answer) if answer else route.abort())
                self.fill(page)
                page.locator('#request [type=submit]').click()
                expect(page.locator('#request-status')).to_contain_text('Écrivez-nous à contact@dsig-consulting.com')
                self.assertEqual(page.locator('[name=message]').input_value(), 'Besoin fictif')
                self.assertTrue(page.locator('#request [type=submit]').is_enabled())
                page.context.close()
        self.assertEqual(self.stored(), [])

    def test_invalid_input_and_unknown_parameters(self):
        page = self.open('?offre=__proto__&demande=%3Cscript%3E#request')
        self.assertEqual(page.locator('[name=solution]').input_value(), '')
        # An unknown request type preselects nothing: there is no default type, the visitor chooses.
        self.assertEqual(page.locator('[name=besoin]').input_value(), '')
        page.locator('#request [type=submit]').click()
        expect(page.locator('#request-status')).to_contain_text('Vérifiez les champs signalés')
        self.assertEqual((self.posts, self.errors), ([], []))

    def test_rate_limit_message(self):
        contact_service.LIMITER.allow = lambda client: False
        page = self.open('en.html?offre=saas&demande=devis#request')
        self.fill(page)
        page.locator('#request [type=submit]').click()
        expect(page.locator('#request-status')).to_contain_text('Too many requests')
        self.assertEqual(self.stored(), [])

    def test_without_javascript_nothing_can_be_sent(self):
        page = self.open('', java_script_enabled=False)
        self.assertTrue(page.locator('#request [type=submit]').is_disabled())
        expect(page.locator('#request-unavailable')).to_be_visible()


if __name__ == '__main__':
    unittest.main()
