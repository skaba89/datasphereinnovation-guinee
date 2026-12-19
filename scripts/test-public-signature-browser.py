"""V360 redesign in a real browser: menu, keyboard, form states, contrast. Real service code, throwaway data."""
import functools
import pathlib
import re
import sys
import threading
import time
import unittest
from playwright.sync_api import sync_playwright, expect

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from preview_public_signature import SignatureRehearsal, contact_service  # noqa: E402
RATIOS = re.search(r'RATIOS = """(.*?)"""', (ROOT / 'scripts/test-public-buttons-browser.py').read_text(encoding='utf-8'), re.S)[1].replace('\\\\', '\\')


class SignatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rehearsal = SignatureRehearsal()
        cls.base = cls.rehearsal.url
        threading.Thread(target=cls.rehearsal.http.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.rehearsal.http.shutdown()
        cls.rehearsal.close()

    def setUp(self):
        contact_service.LIMITER = contact_service.RateLimiter()
        with contact_service.connect() as db:
            db.execute('DELETE FROM contact_requests')

    def stored(self):
        with contact_service.connect() as db:
            return db.execute('SELECT count(*) FROM contact_requests').fetchone()[0]

    @staticmethod
    def slow(route):
        time.sleep(.5)
        route.continue_()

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
        for width in (320, 360, 390, 768, 1440):
            for path in ('', 'en.html'):
                with self.subTest(width=width, path=path):
                    page = self.open(path, width)
                    page.locator('.hero .btn').click()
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
        page.locator('#links>.btn').click()
        expect(page.locator('#links')).to_be_hidden()
        expect(page.locator('#f-org')).to_be_in_viewport()
        page = self.open()
        self.assertEqual(page.locator('#links>a:visible,#links>details').all_inner_texts()[:5], ['Expertises', 'Secteurs', 'Offres', 'À propos', 'English'])
        sectors = page.locator('#links summary', has_text='Secteurs')
        sectors.focus()
        page.keyboard.press('Enter')
        expect(page.locator('#links a[href="/secteurs-mines.html"]')).to_be_visible()
        page.keyboard.press('Escape')
        expect(page.locator('#links a[href="/secteurs-mines.html"]')).to_be_hidden()
        expect(sectors).to_be_focused()
        page.locator('#links a', has_text='English').click()
        expect(page).to_have_url(self.base + 'en.html')

    def test_keyboard_only(self):
        page = self.open()
        page.keyboard.press('Tab')
        self.assertEqual(page.evaluate('document.activeElement.getAttribute("href")'), '#main')
        page.locator('.hero .btn').focus()
        self.assertNotEqual(page.evaluate('getComputedStyle(document.activeElement).outlineStyle'), 'none')
        page.keyboard.press('Enter')
        expect(page.locator('#f-org')).to_be_focused()
        for text in ('Organisation fictive', 'nom@example.com', 'Sujet fictif', 'Message fictif'):
            page.keyboard.type(text)
            page.keyboard.press('Tab')
        self.assertIn('confidentialite', page.evaluate('document.activeElement.href'))
        page.keyboard.press('Tab')
        page.keyboard.press('Enter')
        expect(page.locator('#demande-status')).to_contain_text('Votre demande est enregistrée. Nous vous répondrons')
        expect(page.locator('#demande-status')).to_be_focused()

    def test_valid_request_is_confirmed(self):
        for path, word in (('', 'Votre demande est enregistrée'), ('en.html', 'Your request has been recorded')):
            page = self.open(path)
            self.fill(page)
            page.click('#demande button')
            expect(page.locator('#demande-status')).to_contain_text(word)
            expect(page.locator('#f-message')).to_have_value('')
            # The internal request identifier (UUID) is never shown to the visitor.
            self.assertIsNone(re.search(r'[0-9a-f]{8}-[0-9a-f]{4}-', page.locator('#demande-status').inner_text()))
            self.assertEqual(len(self.sent), 1)
            self.assertEqual(set(self.sent[0]), {'org', 'email', 'sujet', 'message', 'website', 'language'})
            self.assertEqual(self.errors, [])
        # Same request again (in English): the first reference is returned and nothing more is stored.
        self.assertEqual(self.stored(), 1)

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
        for email, text in (('panne@example.com', 'n’a pas abouti'), ('personne@entreprise.com', 'adresse fictive')):
            self.fill(page, email)
            page.click('#demande button')
            expect(status).to_contain_text(text)
            expect(status).to_have_attribute('data-kind', 'error')
            expect(page.locator('#f-message')).to_have_value('Message fictif de test.')
            expect(page.locator('#demande button')).to_be_enabled()
        for _ in range(contact_service.CLIENT_LIMIT):
            contact_service.LIMITER.allow('127.0.0.1')
        self.fill(page)
        page.click('#demande button')
        expect(status).to_contain_text('Trop de demandes')
        self.assertEqual(self.stored(), 0)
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
        # A slow connection, so that both clicks really happen before the answer.
        page.route('**/api/contact', self.slow)
        page.dblclick('#demande button')
        page.evaluate("document.getElementById('demande').requestSubmit()")
        expect(page.locator('#demande-status')).to_contain_text('Votre demande est enregistrée. Nous vous répondrons')
        self.assertEqual((len(self.sent), self.stored()), (1, 1))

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
        page.locator('.jobs li', has_text='Finance, audit').locator('a').click()
        expect(page.locator('#f-sujet')).to_have_value('Candidature : Finance, audit & conseil')
        page.fill('#f-sujet', 'Mon sujet')
        page.locator('.jobs li', has_text='Cybersécurité').locator('a').click()
        expect(page.locator('#f-sujet')).to_have_value('Mon sujet')

    def test_example_leads_to_a_prefilled_request(self):
        for width in (360, 1440):
            for path, subject in (('', 'Relier des données dispersées'), ('en.html', 'Connecting scattered data')):
                page = self.open(path, width)
                page.locator('.hero .ghost').click()
                expect(page.locator('#exemple h2')).to_be_in_viewport()
                page.locator('#exemple .ghost').click()
                expect(page.locator('#f-sujet')).to_have_value(subject)
                expect(page.locator('#f-org')).to_be_in_viewport()

    def test_truck_labels_never_cover_the_title(self):
        for width, height in ((320, 640), (390, 844), (768, 1024), (1020, 800), (1021, 700), (1180, 760), (1280, 720), (1366, 768), (1440, 900), (1680, 1050), (1920, 1080), (2560, 1300)):
            for path in ('', 'en.html'):
                with self.subTest(width=width, path=path):
                    page = self.open(path, width)
                    page.set_viewport_size({'width': width, 'height': height})
                    hits = page.evaluate('''() => {const ranges=[...document.querySelectorAll('.hero h1 span,.hero .in>p,.hero .go a')].flatMap(e=>{const r=document.createRange();r.selectNodeContents(e);return [...r.getClientRects()]});
                        const labels=[...document.querySelectorAll('.tags li,.tags strong,.tags figcaption')].filter(e=>e.getClientRects().length).map(e=>e.getBoundingClientRect());
                        if(labels.length!==5)throw Error('labels: '+labels.length);
                        const cut=labels.filter(l=>l.left<0||l.right>innerWidth).length;
                        return cut+ranges.filter(a=>labels.some(b=>a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom)).length}''')
                    self.assertEqual(hits, 0)

    def test_every_page_fits_every_screen(self):
        names = sorted(p.name for p in (pathlib.Path(self.rehearsal.tmp.name) / 'site').glob('*.html'))
        self.assertGreater(len(names), 110)
        for width in (320, 390, 768, 1021, 1440, 1920):
            page = self.open(width=width)
            for name in names if width in (320, 1021) else ['index.html', 'en.html', 'secteurs.html', 'offers-saas.html', 'expertise-en-appels-d-offres-marches.html', 'privacy-en.html', '404.html']:
                with self.subTest(width=width, page=name):
                    page.goto(self.base + name)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
            if width > 1020:
                for label in ('Expertises', 'Secteurs', 'Offres'):
                    page.goto(self.base)
                    page.locator('#links summary', has_text=label).click()
                    box = page.locator('#links details[open] .corporate-mega-panel').bounding_box()
                    self.assertTrue(box['x'] >= 0 and box['x'] + box['width'] <= width and box['y'] + box['height'] <= 900, (width, label, box))
            self.assertEqual(self.errors, [])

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
