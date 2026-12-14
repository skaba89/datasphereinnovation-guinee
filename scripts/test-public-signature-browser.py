"""V360 redesign in a real browser: menu, keyboard, form states, contrast. Simulated sending only."""
import functools
import pathlib
import re
import subprocess
import unittest
from playwright.sync_api import sync_playwright, expect

ROOT = pathlib.Path(__file__).resolve().parents[1]
RATIOS = re.search(r'RATIOS = """(.*?)"""', (ROOT / 'scripts/test-public-buttons-browser.py').read_text(encoding='utf-8'), re.S)[1].replace('\\\\', '\\')


class SignatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.process = subprocess.Popen(['node', 'scripts/preview-public-signature.mjs', '--port', '0'], cwd=ROOT, stdout=subprocess.PIPE, text=True)
        cls.base = re.search(r'http://127\.0\.0\.1:\d+/', cls.process.stdout.readline())[0]
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.process.terminate()
        cls.process.wait(10)
        cls.process.stdout.close()

    @staticmethod
    def reply(body, route):
        route.fulfill(status=201, body=body)

    def open(self, path='', width=1440, **options):
        context = self.browser.new_context(viewport={'width': width, 'height': 900}, reduced_motion='reduce', **options)
        self.addCleanup(context.close)
        page = context.new_page()
        self.sent, self.errors = [], []
        page.on('request', lambda r: self.sent.append(r.post_data_json) if r.method == 'POST' else None)
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        page.on('request', lambda r: self.assertTrue(r.url.startswith(self.base), r.url))
        page.goto(self.base + path)
        return page

    def fill(self, page, email='nom@example.com', subject='Architecture Data'):
        page.fill('#f-org', 'Organisation fictive')
        page.fill('#f-email', email)
        page.fill('#f-sujet', subject)
        page.fill('#f-message', 'Message fictif de test.')

    def test_main_button_leads_to_the_fields(self):
        for width in (320, 390, 768, 1440):
            for path in ('', 'en.html'):
                with self.subTest(width=width, path=path):
                    page = self.open(path, width)
                    page.locator('.sig-actions .btn').click()
                    expect(page.locator('#f-org')).to_be_in_viewport()
                    if width == 1440:
                        expect(page.locator('#f-org')).to_be_focused()
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)

    def test_menu_mobile_and_desktop(self):
        page = self.open(width=390)
        menu = page.locator('#menu')
        expect(page.locator('#links')).to_be_hidden()
        menu.click()
        expect(menu).to_have_attribute('aria-expanded', 'true')
        page.keyboard.press('Escape')
        expect(menu).to_have_attribute('aria-expanded', 'false')
        expect(menu).to_be_focused()
        menu.click()
        page.locator('#links .sig-menu-contact').click()
        expect(page.locator('#links')).to_be_hidden()
        expect(page.locator('#f-org')).to_be_in_viewport()
        page = self.open()
        self.assertEqual(page.locator('#links>a:visible,#links>details').all_inner_texts()[:5], ['Expertises', 'Offres', 'Solutions', 'Secteurs', 'À propos'])
        sectors = page.locator('#links summary')
        sectors.focus()
        page.keyboard.press('Enter')
        expect(page.locator('#links details a').first).to_be_visible()
        page.keyboard.press('Escape')
        expect(page.locator('#links details a').first).to_be_hidden()
        expect(sectors).to_be_focused()
        page.locator('#links a', has_text='English').click()
        expect(page).to_have_url(self.base + 'en.html')

    def test_keyboard_only(self):
        page = self.open()
        page.keyboard.press('Tab')
        self.assertEqual(page.evaluate('document.activeElement.getAttribute("href")'), '#main')
        page.locator('.sig-actions .btn').focus()
        self.assertNotEqual(page.evaluate('getComputedStyle(document.activeElement).outlineStyle'), 'none')
        page.keyboard.press('Enter')
        expect(page.locator('#f-org')).to_be_focused()
        for text in ('Organisation fictive', 'nom@example.com', 'Sujet fictif', 'Message fictif'):
            page.keyboard.type(text)
            page.keyboard.press('Tab')
        self.assertIn('confidentialite', page.evaluate('document.activeElement.href'))
        page.keyboard.press('Tab')
        page.keyboard.press('Enter')
        expect(page.locator('#demande-status')).to_contain_text('APERCU-')
        expect(page.locator('#demande-status')).to_be_focused()

    def test_valid_request_is_confirmed(self):
        for path, word in (('', 'Aucun message n’a été envoyé'), ('en.html', 'No message was sent')):
            page = self.open(path)
            self.fill(page)
            page.click('#demande button')
            expect(page.locator('#demande-status')).to_contain_text(word)
            expect(page.locator('#f-message')).to_have_value('')
            self.assertEqual(len(self.sent), 1)
            self.assertEqual(set(self.sent[0]), {'org', 'email', 'sujet', 'message', 'website', 'language'})
            self.assertEqual(self.errors, [])

    def test_invalid_request_is_explained_and_not_sent(self):
        page = self.open()
        page.click('#demande button')
        expect(page.locator('#demande [aria-invalid]')).to_have_count(4)
        expect(page.locator('#f-org')).to_be_focused()
        expect(page.locator('#e-org')).to_have_text('Indiquez votre organisation.')
        self.fill(page, email='pas-une-adresse')
        page.fill('#f-message', '   ')
        page.click('#demande button')
        expect(page.locator('#demande [aria-invalid]')).to_have_count(2)
        expect(page.locator('#f-email')).to_be_focused()
        page.fill('#f-email', 'nom@example.com')
        expect(page.locator('#e-email')).to_have_text('')
        self.assertEqual(self.sent, [])

    def test_failures_never_look_like_a_receipt(self):
        page = self.open()
        status = page.locator('#demande-status')
        for email, text in (('panne@example.com', 'n’a pas abouti'), ('limite@example.com', 'Trop de demandes'), ('personne@entreprise.com', 'adresse fictive')):
            self.fill(page, email)
            page.click('#demande button')
            expect(status).to_contain_text(text)
            expect(status).to_have_attribute('data-kind', 'error')
            expect(page.locator('#f-message')).to_have_value('Message fictif de test.')
            expect(page.locator('#demande button')).to_be_enabled()
        for body in ('{}', '<html>', '{"id":"X1","message":"ok"}'):
            page.route('**/api/contact', functools.partial(self.reply, body))
            status.evaluate("node => { node.textContent = ''; }")
            page.click('#demande button')
            expect(status).to_contain_text('n’a pas abouti')
            page.unroute('**/api/contact')
        page.route('**/api/contact', lambda route: route.abort())
        status.evaluate("node => { node.textContent = ''; }")
        page.click('#demande button')
        expect(status).to_contain_text('contact@dsig-consulting.com')

    def test_double_click_sends_once(self):
        page = self.open()
        self.fill(page)
        page.dblclick('#demande button')
        page.evaluate("document.getElementById('demande').requestSubmit()")
        expect(page.locator('#demande-status')).to_contain_text('APERCU-')
        self.assertEqual(len(self.sent), 1)

    def test_subject_is_prefilled(self):
        page = self.open('expertise-architecture-data.html')
        page.click('#expertise-contact')
        expect(page.locator('#f-sujet')).to_have_value('Architecture Data')
        expect(page.locator('#f-org')).to_be_in_viewport()
        page = self.open('expertise-en-data-engineering.html')
        page.click('#expertise-contact')
        expect(page.locator('#f-sujet')).to_have_value('Data Engineering')
        page = self.open('offres-saas.html')
        page.locator('a[href*="offre-saas-2"]').click()
        expect(page.locator('#f-sujet')).to_have_value(re.compile('^Demande de démonstration'))
        page = self.open('?sujet=<b>x</b>')
        expect(page.locator('#f-sujet')).to_have_value('')
        page.locator('.sector-choice', has_text='Santé').click()
        expect(page.locator('#f-sujet')).to_have_value('Conseil et expertise : Santé')
        page.fill('#f-sujet', 'Mon sujet')
        page.locator('.sector-choice', has_text='Commerce').click()
        expect(page.locator('#f-sujet')).to_have_value('Mon sujet')

    def test_without_javascript_nothing_can_be_sent(self):
        page = self.open(java_script_enabled=False)
        expect(page.locator('#demande button')).to_be_disabled()
        expect(page.locator('.sig-off')).to_be_visible()
        expect(page.locator('.sig-mail a')).to_have_attribute('href', 'mailto:contact@dsig-consulting.com')

    def test_buttons_stay_readable(self):
        for path in ('', 'en.html', 'offres-saas.html', 'offers-saas.html', 'expertise-architecture-data.html'):
            for text, ratio in self.open(path).evaluate(RATIOS):
                with self.subTest(page=path, button=text):
                    self.assertGreaterEqual(ratio, 4.5)


if __name__ == '__main__':
    unittest.main()
