"""Browser acceptance tests: isolated loopback server and fictitious records."""
import json
import os
import re
import tempfile
import threading
import time
import unittest
import subprocess
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from playwright.sync_api import sync_playwright, expect
import server


# WCAG 2.1 AA contrast of visible text over an opaque plain background (images and gradients are skipped).
LOW_CONTRAST = """() => {
 const parts = c => { const m = c.match(/[\\d.]+/g).map(Number); return m.length < 4 ? [...m, 1] : m };
 const light = c => { const f = c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4 }); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2] };
 const low = [], walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
 while (walker.nextNode()) {
  const text = walker.currentNode.textContent.trim(), e = walker.currentNode.parentElement;
  if (!text || !e.checkVisibility({opacityProperty: true, visibilityProperty: true}) || e.closest('.skip-link,.skip')) continue;
  let back = [255, 255, 255, 1], plain = true;
  for (let n = e; n; n = n.parentElement) {
   const s = getComputedStyle(n), c = parts(s.backgroundColor);
   if (s.backgroundImage !== 'none' || (c[3] > 0 && c[3] < 1)) { plain = false; break }
   if (c[3] === 1) { back = c; break }
  }
  const s = getComputedStyle(e), front = parts(s.color);
  if (!plain || front[3] < 1) continue;
  const a = light(front), b = light(back), ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05), size = parseFloat(s.fontSize);
  if (ratio < (size >= 24 || (size >= 18.66 && +s.fontWeight >= 700) ? 3 : 4.5)) low.push(ratio.toFixed(2) + ' ' + text.slice(0, 60));
 }
 return low }"""


class PublicExportBrowserTests(unittest.TestCase):
    def test_export_styles_and_deferred_menu(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / 'public'
            subprocess.run(['node', 'scripts/build-public-site.mjs', str(site),
                            'contact@dsig-consulting.com'], check=True,
                           cwd=Path(__file__).resolve().parent)
            # Serve the export with the exact CSP of the public image (deploy/public/Caddyfile).
            caddyfile = (Path(__file__).resolve().parent / 'deploy' / 'public' / 'Caddyfile').read_text(encoding='utf-8')
            policy = re.search(r'Content-Security-Policy "([^"]+)"', caddyfile).group(1)
            class PublicHandler(SimpleHTTPRequestHandler):
                def end_headers(self):
                    self.send_header('Content-Security-Policy', policy)
                    super().end_headers()
            http = ThreadingHTTPServer(('127.0.0.1', 0), partial(PublicHandler, directory=site))
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    page = browser.new_page(viewport={'width':390,'height':844})
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    violations = []
                    page.on('console', lambda message: violations.append(message.text) if 'Content Security Policy' in message.text else None)
                    for route in ('/', '/en.html', '/secteurs-mines.html', '/blog.html', '/expertise-data-engineering.html'):
                        with self.subTest(route=route):
                            response = page.goto(f'http://127.0.0.1:{http.server_port}{route}')
                            self.assertEqual(response.status, 200)
                            expect(page.locator('h1')).to_be_visible()
                            self.assertEqual(page.evaluate('document.styleSheets.length'), 1)
                            self.assertGreater(page.evaluate('document.styleSheets[0].cssRules.length'), 0)
                            if route in ('/', '/en.html'):
                                expect(page.locator('[data-icon] svg').first).to_be_attached()
                                page.locator('#menu').click()
                                expect(page.locator('#menu')).to_have_attribute('aria-expanded', 'true')
                                page.keyboard.press('Escape')
                                expect(page.locator('#menu')).to_have_attribute('aria-expanded', 'false')
                    page.set_viewport_size({'width':1440,'height':900})
                    for route in ('/', '/en.html', '/secteurs.html', '/sectors.html', '/secteurs-mines.html', '/expertise-data-engineering.html', '/offres-saas.html', '/blog.html'):
                        with self.subTest(contrast=route):
                            page.goto(f'http://127.0.0.1:{http.server_port}{route}')
                            self.assertEqual(page.evaluate(LOW_CONTRAST), [])
                    page.set_viewport_size({'width':390,'height':844})
                    # V161: legal and privacy notices reachable from the footer, responsive, explicit pending state.
                    for home, label, route in (('/', 'Mentions légales', '/mentions-legales.html'), ('/en.html', 'Legal notice', '/legal-en.html'),
                                               ('/', 'Confidentialité', '/confidentialite.html'), ('/en.html', 'Privacy notice', '/privacy-en.html')):
                        with self.subTest(route=route):
                            page.goto(f'http://127.0.0.1:{http.server_port}{home}')
                            page.locator('footer').get_by_role('link', name=label, exact=True).click()
                            page.wait_for_url(f'**{route}')
                            expect(page.locator('h1')).to_have_count(1)
                            expect(page.locator('[role=note]')).to_be_visible()
                            self.assertEqual(page.locator('meta[name=robots]').get_attribute('content'), 'noindex,nofollow')
                            self.assertEqual(page.evaluate('document.styleSheets.length'), 1)
                            for width in (360, 768, 1280):
                                page.set_viewport_size({'width':width,'height':900})
                                self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), f'{route} overflow at {width}px')
                            page.set_viewport_size({'width':390,'height':844})
                    self.assertEqual(errors, [])
                    self.assertEqual(violations, [])
                    browser.close()
            finally:
                http.shutdown()
                thread.join()
                http.server_close()


class PublicContactFormBrowserTests(unittest.TestCase):
    """V175: public form (built with test-only validated legal data) against a mocked /api/contact."""
    def test_public_form_submission_states(self):
        root = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / 'public'
            helper = Path(tmp) / 'build-form.mjs'
            helper.write_text('\n'.join((
                "import {build} from " + json.dumps((root / 'scripts' / 'build-public-site.mjs').as_uri()) + ";",
                "import {legalFields} from " + json.dumps((root / 'scripts' / 'legal-content.mjs').as_uri()) + ";",
                "const fields=legalFields.map(f=>({...f,value:'Valeur validée '+f.id,confirmed:true,source:'Pièce de recette',validatedBy:'Validateur de recette'}));",
                "build(process.argv[2],'contact@dsig-consulting.com',{form:true,fields});",
            )), encoding='utf-8')
            subprocess.run(['node', str(helper), str(site)], check=True, cwd=root)
            caddy = subprocess.run(['node', 'scripts/public-caddyfile.mjs', 'deploy/public/Caddyfile', 'enabled'], check=True, cwd=root,
                                   capture_output=True, text=True).stdout
            policy = re.search(r'Content-Security-Policy "([^"]+)"', caddy).group(1)
            class PublicHandler(SimpleHTTPRequestHandler):
                def end_headers(self):
                    self.send_header('Content-Security-Policy', policy)
                    super().end_headers()
            http = ThreadingHTTPServer(('127.0.0.1', 0), partial(PublicHandler, directory=site))
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    page = browser.new_page(viewport={'width':390,'height':844})
                    errors, violations, calls = [], [], []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.on('console', lambda m: violations.append(m.text) if 'Content Security Policy' in m.text else None)
                    replies = []
                    def api(route):
                        calls.append(json.loads(route.request.post_data))
                        status, body = replies.pop(0)
                        route.fulfill(status=status, content_type='application/json', body=json.dumps(body))
                    page.route('**/api/contact', api)
                    page.goto(f'http://127.0.0.1:{http.server_port}/')
                    form = page.locator('#request')
                    status = page.locator('#request-status')
                    # Client-side validation: nothing is sent.
                    form.locator('[type=submit]').click()
                    expect(status).to_have_text('Vérifiez les champs signalés.')
                    self.assertEqual(calls, [])
                    for name, value in {'nom':'Visiteur fictif','org':'Org fictive','email':'visiteur@example.invalid','message':'Demande fictive'}.items():
                        form.locator(f'[name={name}]').fill(value)
                    form.locator('[name=besoin]').select_option('Formation')
                    form.locator('[name=consent]').check()
                    replies.append((201, {'id':'ref-1', 'message':'Votre demande est enregistrée. Référence : ref-1'}))
                    # Double click in the same tick: only one request leaves the browser.
                    page.evaluate("() => { const b = document.querySelector('#request [type=submit]'); b.click(); b.click(); }")
                    # Fixed confirmation: the internal identifier is never shown to the visitor.
                    expect(status).to_have_text('Votre demande est enregistrée. Nous vous répondrons à l’adresse e-mail indiquée.')
                    expect(status).not_to_contain_text('ref-1')
                    self.assertEqual(len(calls), 1)
                    self.assertEqual({k: calls[0][k] for k in ('besoin','consent','language','website')},
                                     {'besoin':'Formation','consent':True,'language':'fr','website':''})
                    self.assertNotIn('telephone', calls[0])  # no phone number is collected
                    expect(form.locator('[name=nom]')).to_have_value('')  # reset after success
                    # No request type is preselected: after the reset the visitor chooses again.
                    expect(form.locator('[name=besoin]')).to_have_value('')
                    # Server-side refusal and outage: explicit messages, email fallback.
                    for name, value in {'nom':'Visiteur','org':'Org','email':'v@example.invalid','message':'Encore'}.items():
                        form.locator(f'[name={name}]').fill(value)
                    form.locator('[name=besoin]').select_option('Autre demande')
                    form.locator('[name=consent]').check()
                    replies.append((400, {'error':'Adresse e-mail invalide.'}))
                    form.locator('[type=submit]').click()
                    expect(status).to_have_text('Adresse e-mail invalide.')
                    replies.append((503, {'error':'Le formulaire n’est pas encore ouvert.'}))
                    form.locator('[type=submit]').click()
                    expect(status).to_contain_text('contact@dsig-consulting.com')
                    expect(form.locator('[type=submit]')).to_be_enabled()
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
                    page.goto(f'http://127.0.0.1:{http.server_port}/en.html')
                    expect(page.locator('#request [type=submit]')).to_have_text('Send my request')
                    self.assertEqual(errors, [])
                    self.assertEqual(violations, [])
                    browser.close()
            finally:
                http.shutdown()
                http.server_close()
                thread.join()


class BrowserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {'DSIG_MFA_KEY': Fernet.generate_key().decode(), 'DSIG_MFA_REQUIRED_ROLES': 'DIRECTION,CONTROLE,COMPTABLE,AUDITEUR'})
        env.start(); self.addCleanup(env.stop)
        original = (server.DB, server.ADMIN_TOKEN)
        self.addCleanup(lambda: (setattr(server, 'DB', original[0]), setattr(server, 'ADMIN_TOKEN', original[1])))
        server.DB = Path(self.tmp.name) / 'test.sqlite3'
        server.ADMIN_TOKEN = 'fictional-browser-test-bootstrap-' + 'x'*32
        server.RATE.clear(); server.authentication.ATTEMPTS.clear()
        self.http = server.BoundedHTTPServer(('127.0.0.1', 0), server.Handler)
        thread = threading.Thread(target=self.http.serve_forever, daemon=True); thread.start()
        self.addCleanup(self.http.server_close); self.addCleanup(thread.join); self.addCleanup(self.http.shutdown)
        self.url = f'http://127.0.0.1:{self.http.server_address[1]}'
        self.pw = sync_playwright().start(); self.addCleanup(self.pw.stop)
        executable = os.environ.get('DSIG_TEST_CHROMIUM')
        self.browser = self.pw.chromium.launch(**({'executable_path': executable} if executable else {}))
        self.addCleanup(self.browser.close)
        self.context = self.browser.new_context(base_url=self.url); self.addCleanup(self.context.close)
        self.page = self.context.new_page(); self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.password = 'fictional-browser-password-123'

    def seed(self, path, payload):
        response = self.context.request.post(path, data=payload, headers={'Authorization': 'Bearer '+server.ADMIN_TOKEN})
        self.assertEqual(response.status, 201, response.text())
        return response.json()

    def activate(self, username, role, consultant_id=''):
        account = self.seed('/api/admin/accounts', {'username': username, 'role': role, 'consultant_id': consultant_id})
        self.page.goto('/connexion.html')
        for name, value in {'username': username, 'key': account['key'], 'password': self.password}.items():
            self.page.locator(f'#activate [name={name}]').fill(value)
        self.page.locator('#activate button').click()
        expect(self.page.locator('#notice')).to_contain_text('Activation effectuée')
        self.login(username)

    def login(self, username, otp=''):
        for name, value in {'username': username, 'password': self.password, 'otp': otp}.items():
            self.page.locator(f'#signin [name={name}]').fill(value)
        # Wait for the single login request, including slow SQLite/auth work on CI.
        # Never retry a recovery code: a successful server-side login consumes it.
        with self.page.expect_response(
            lambda response: response.request.method == 'POST'
            and response.url == self.url + '/api/auth/login',
            timeout=20000
        ) as pending:
            self.page.locator('#signin button').click()
        response = pending.value
        self.assertEqual(response.status, 200, 'Login HTTP status')
        expect(self.page.locator('#workspace')).to_be_visible(timeout=10000)

    def assert_responsive(self, page_name):
        for width in (360, 768, 1280):
            with self.subTest(page=page_name, width=width):
                self.page.set_viewport_size({'width':width,'height':900})
                self.page.evaluate('document.fonts.ready')
                self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),
                                f'{page_name}: horizontal overflow at {width}px')
        self.page.set_viewport_size({'width':1280,'height':900})



    def test_mfa_qr_browser_lifecycle(self):
        self.activate('qr.browser.qa', 'ADMIN')
        expect(self.page.locator('#modules a')).to_have_count(0)
        qr = self.page.locator('.mfa-qr-box img')
        secret_field = self.page.locator('#secret')
        def enroll():
            self.page.locator('#mfa-setup [name=password]').fill(self.password)
            self.page.locator('#mfa-setup button').click()
            expect(self.page.locator('#mfa-pending')).to_be_visible(timeout=15000)
            expect(qr).to_be_visible()
            expect(qr).to_have_attribute('src', re.compile(r'^data:image/svg[+]xml;base64,'))
            self.page.wait_for_function("() => {const i=document.querySelector('.mfa-qr-box img');return i.complete && i.naturalWidth>0}")
            self.assertTrue(secret_field.input_value())
        def cleared():
            expect(self.page.locator('#mfa-pending')).to_be_hidden()
            expect(secret_field).to_have_value('')
            self.assertIsNone(qr.get_attribute('src'))
        enroll()
        for width in (360, 768, 1280):
            self.page.set_viewport_size({'width':width,'height':900})
            expect(qr).to_be_visible()
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        self.assertTrue(self.page.evaluate("""() => {
            const secret=document.querySelector('#secret').value;
            return !location.href.includes(secret) &&
                !JSON.stringify(localStorage).includes(secret) &&
                !JSON.stringify(sessionStorage).includes(secret);
        }"""))
        self.page.locator('#logout').click()
        expect(self.page.locator('#login')).to_be_visible()
        cleared()
        self.login('qr.browser.qa')
        enroll()
        secret = secret_field.input_value()
        self.page.locator('#mfa-confirm [name=code]').fill(
            server.authentication.totp(secret, int(time.time())//30))
        self.page.locator('#mfa-confirm button').click()
        expect(self.page.locator('#recovery')).to_be_visible(timeout=15000)
        cleared()
        self.assertEqual(len(self.page.locator('#recovery-codes').inner_text().splitlines()), 8)
        self.page.locator('#dismiss-recovery').click()
        expect(self.page.locator('#recovery-codes')).to_have_text('')
        self.assertEqual(self.errors, [])

    def test_premium_login_form_contract(self):
        self.page.goto('/connexion.html')
        expect(self.page.locator('.login-brand')).to_be_visible()
        expect(self.page.locator('header')).to_contain_text('DSIG Business Platform')
        expect(self.page.locator('#signin-username')).to_have_attribute('autocomplete', 'username')
        expect(self.page.locator('#signin-password')).to_have_attribute('autocomplete', 'current-password')
        expect(self.page.locator('#signin-otp')).to_have_attribute('autocomplete', 'one-time-code')
        expect(self.page.locator('#activate-password')).to_have_attribute('minlength', '12')
        for width in (360, 768, 1280, 1440):
            self.page.set_viewport_size({'width':width,'height':900})
            expect(self.page.locator('#signin button')).to_be_visible()
            expect(self.page.locator('#activate button')).to_be_visible()
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        self.page.locator('[data-reveal="signin-password"]').check()
        expect(self.page.locator('#signin-password')).to_have_attribute('type','text')
        self.page.locator('[data-reveal="signin-password"]').uncheck()
        expect(self.page.locator('#signin-password')).to_have_attribute('type','password')
        self.assertEqual(self.errors, [])

    def test_public_pages_responsive(self):
        for path in ('/', '/en.html', '/expertise.html?id=logistique-transport', '/expertise-en.html?id=logistique-transport', '/confidentialite.html', '/privacy-en.html', '/mentions-legales.html', '/legal-en.html', '/connexion.html'):
            with self.subTest(path=path):
                response = self.page.goto(path)
                self.assertEqual(response.status, 200)
                expect(self.page.locator('h1')).to_be_visible()
                self.assert_responsive(path)
        self.assertEqual(self.errors, [])

    def test_public_intake_and_catalogue(self):
        self.page.goto('/')
        expect(self.page.locator('h1')).to_be_visible()
        self.assertNotIn('MineFleet360', self.page.content())
        self.assertNotIn('Guinée Logistique', self.page.content())
        self.assertEqual(self.context.request.get('/api/admin/crm/catalogue').status,401)
        self.assertEqual(self.context.request.get('/catalogue.js').status, 404)
        for name,value in {'nom':'Client fictif','org':'Entreprise fictive','email':'qa@example.invalid','message':'Demande de recette navigateur'}.items():
            self.page.locator(f'#request [name={name}]').fill(value)
        # Issue #156: optional phone / WhatsApp (native validation) and the new request types.
        options=self.page.locator('#need option').evaluate_all('(nodes) => nodes.map(o => o.value)')
        self.assertTrue({'Demande de devis','Formation','Autre demande'} <= set(options), options)
        phone=self.page.locator('#request [name=telephone]')
        expect(phone).to_have_attribute('type','tel')
        phone.fill('abc')
        self.assertFalse(phone.evaluate('el => el.checkValidity()'))
        phone.fill('+224 620 00 00 00')
        self.assertTrue(phone.evaluate('el => el.checkValidity()'))
        self.page.locator('#need').select_option(label='Formation')
        self.page.locator('#request [name=consent]').check()
        self.page.locator('#request [type=submit]').click()
        expect(self.page.locator('#request-status')).to_contain_text('Demande enregistrée localement')
        self.page.goto('/admin.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#dashboard')).to_be_visible()
        expect(self.page.locator('#rows')).to_contain_text('+224 620 00 00 00')
        expect(self.page.locator('#rows')).to_contain_text('Accusé de réception')
        expect(self.page.locator('#rows')).to_contain_text('Notification interne')
        expect(self.page.locator('#mail-summary')).to_contain_text('En attente : 2')
        self.assertEqual(self.errors, [])

    def test_browser_prospect_to_paid_contract(self):
        profile = self.seed('/api/admin/consultants', {'name':'Consultant V81 fictif','email':'v81@example.invalid','role':'Data Engineer','skills':'Python','location':'Guinée','experience':'5','availability':'Immédiate','notes':'','status':'DISPONIBLE'})
        def fill(form, values):
            for name, value in values.items():
                self.page.locator(f'{form} [name={name}]').fill(value)
        def module(name, workspace='#workspace'):
            self.page.locator(f'#modules a[href="{name}.html"]').click()
            expect(self.page.locator(workspace)).to_be_visible()
        def logout():
            self.page.goto('/connexion.html')
            expect(self.page.locator('#workspace')).to_be_visible()
            self.page.locator('#logout').click()
            expect(self.page.locator('#login')).to_be_visible()
            server.authentication.ATTEMPTS.clear()

        self.page.goto('/')
        fill('#request', {'nom':'Prospect V81','org':'Client V81 fictif','email':'prospect81@example.invalid','message':'Audit data fictif'})
        self.page.locator('#need').select_option(label='Mission en régie')
        self.page.locator('#request [name=consent]').check()
        self.page.locator('#request [type=submit]').click()
        expect(self.page.locator('#request-status')).to_contain_text('Demande enregistrée localement')
        self.activate('commercial.v81','COMMERCIAL')
        module('admin','#dashboard')
        lead = self.page.locator('#rows tr').filter(has_text='Client V81 fictif')
        expect(lead.get_by_role('button',name='Créer une opportunité CRM')).to_have_count(0)
        expect(lead.get_by_role('button',name='Qualifier le prospect CRM')).to_have_count(0)
        # The web request already created an automatic CRM prospect with a 48 h follow-up.
        expect(lead.get_by_role('link',name='Prospect CRM automatique : Mission en régie')).to_be_visible()
        lead.get_by_label('Nouveau statut pour Client V81 fictif').select_option('QUALIFIEE')
        lead.get_by_role('button',name='Enregistrer',exact=True).click()
        expect(self.page.locator('#notice')).to_contain_text('Statut enregistré')
        lead.get_by_role('button',name='Qualifier le prospect CRM').click()
        expect(lead.get_by_role('link',name='Opportunité CRM',exact=False)).to_be_visible()
        lead.get_by_role('link',name='Opportunité CRM',exact=False).click()
        expect(self.page.locator('#rows')).to_contain_text('Client V81 fictif')
        self.page.locator('.app-sidebar a[href="quotes.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#lookup').fill('Client V81 fictif')
        self.page.locator('#find').click()
        expect(self.page.locator('#opportunity option')).to_have_count(2)
        self.page.locator('#opportunity').select_option(index=1)
        fill('#editor', {'title':'Audit navigateur V81','scope':'Diagnostic fictif','days':'10','rate':'600','daily_cost':'400','valid_until':'2099-01-01','terms':'Recette fictive'})
        self.page.locator('#editor [name=currency]').select_option('EUR')
        self.assertEqual(self.page.locator('#editor [name=status] option').evaluate_all('(nodes) => nodes.map(o => o.value)'),['BROUILLON','PROPOSE'])
        self.page.locator('#editor [name=status]').select_option('PROPOSE')
        self.page.locator('#save').click()
        quote = self.page.locator('#rows tr').filter(has_text='Audit navigateur V81')
        expect(quote).to_contain_text('PROPOSE')
        expect(quote.locator('.row-actions')).not_to_have_attribute('open','')
        quote.locator('.row-actions summary').click()
        expect(quote.get_by_role('button',name='Aperçu PDF')).to_be_visible()
        quote.locator('.row-actions summary').press('Escape')
        expect(quote.locator('.row-actions')).not_to_have_attribute('open','')
        quote.locator('.row-actions summary').click()
        quote.get_by_role('button',name='Aperçu PDF').click()
        expect(self.page.locator('#proposal-document')).to_contain_text('Audit navigateur V81')
        self.page.locator('#close-proposal').click()
        if quote.locator('.row-actions').get_attribute('open') is None:
            quote.locator('.row-actions summary').click()
        with self.page.expect_download() as download:
            quote.get_by_role('button',name='Télécharger le PDF',exact=True).click()
        self.assertRegex(download.value.suggested_filename, r'^DSIG-\d{4}-[0-9A-F]{8}-v1\.pdf$')
        self.assertTrue(Path(download.value.path()).read_bytes().startswith(b'%PDF-1.4'))
        expect(self.page.locator('#notice')).to_contain_text('téléchargé')
        if quote.locator('.row-actions').get_attribute('open') is not None:
            quote.locator('.row-actions summary').click()
        quote.get_by_label('Preuve de transmission ou décision').fill('Transmission fictive V81')
        quote.get_by_role('button',name='Enregistrer le suivi').click()
        expect(self.page.locator('#notice')).to_contain_text('Suivi enregistré')
        expect(quote).to_contain_text('Transmission enregistrée')
        quote.locator('.row-actions summary').click()
        expect(quote.get_by_role('button',name='Modifier')).to_be_disabled()
        quote.locator('form select').select_option('ACCEPTE')
        quote.get_by_label('Preuve de transmission ou décision').fill('Acceptation fictive V81')
        quote.get_by_role('button',name='Enregistrer le suivi').click()
        expect(quote).to_contain_text('Contrat signé non enregistré')
        quote.get_by_label('Référence contrat').fill('V81-CONTRAT')
        quote.get_by_label('Date de signature').fill('2020-01-01')
        quote.get_by_label('Preuve de signature').fill('Signature fictive V81')
        quote.get_by_role('button',name='Enregistrer le contrat signé').click()
        expect(quote).to_contain_text('Contrat signé enregistré : V81-CONTRAT')
        logout()

        self.activate('projet.v81','PROJET')
        module('missions')
        expect(self.page.locator('#quote option')).to_have_count(2)
        self.page.locator('#quote').select_option(index=1)
        expect(self.page.locator('#mission [name=contract_ref]')).to_have_value('V81-CONTRAT')
        self.page.locator('#consultant').select_option(profile['id'])
        fill('#mission', {'start_date':'2020-01-01','end_date':'2020-01-31'})
        self.page.locator('#mission button[type=submit], #mission button:not([type])').click()
        expect(self.page.locator('#rows')).to_contain_text('Audit navigateur V81')
        logout()

        self.activate('consultant.v81','CONSULTANT',profile['id'])
        module('my-activity')
        self.page.locator('#mission').select_option(label='Audit navigateur V81 (REGIE)')
        fill('#cra', {'work_date':'2020-01-08','worked':'1','billable':'1','expenses':'25','description':'CRA fictif V81'})
        self.page.locator('#cra button').click()
        expect(self.page.locator('#rows')).to_contain_text('SOUMIS')
        logout()

        self.login('projet.v81')
        module('missions')
        mission_row=self.page.locator('#rows tr').filter(has_text='Audit navigateur V81')
        mission_row.locator('.row-actions summary').click()
        mission_row.get_by_role('button',name='CRA',exact=True).click()
        activity = self.page.locator('#entries tr').filter(has_text='CRA fictif V81')
        activity.get_by_role('button',name='VALIDE',exact=True).click()
        expect(activity).to_contain_text('VALIDE')
        expect(self.page.locator('#notice')).to_contain_text('CRA traité')
        expect(self.page.locator('#rows')).to_contain_text('425')
        logout()

        # The same mission now flows through finance and management.
        from decimal import Decimal
        def activate_mfa(username, role):
            self.activate(username, role)
            expect(self.page.locator('#modules a')).to_have_count(0)
            self.page.locator('#mfa-setup [name=password]').fill(self.password)
            self.page.locator('#mfa-setup button').click()
            expect(self.page.locator('#mfa-pending')).to_be_visible()
            secret = self.page.locator('#secret').input_value()
            self.page.locator('#mfa-confirm [name=code]').fill(server.authentication.totp(secret, int(time.time())//30))
            self.page.locator('#mfa-confirm button').click()
            expect(self.page.locator('#recovery')).to_be_visible()
            code = self.page.locator('#recovery-codes').inner_text().splitlines()[0]
            self.page.locator('#dismiss-recovery').click()
            self.login(username, code)

        def amounts(row, expected):
            for index, value in expected.items():
                cell = row.locator('td').nth(index)
                expect(cell).to_be_visible()
                self.assertEqual(Decimal(cell.inner_text()), Decimal(value))

        activate_mfa('comptable.v82','COMPTABLE')
        module('billing')
        self.page.locator('#invoice-mission').select_option(label='Client V81 fictif / Audit navigateur V81 (EUR)')
        fill('#invoice', {'reference':'V82-CREANCE','amount':'601','due_date':'2020-02-01'})
        self.page.locator('#invoice button').click()
        expect(self.page.locator('#notice')).to_contain_text('Montant supérieur au disponible facturable validé')
        expect(self.page.locator('#rows tr')).to_have_count(0)
        fill('#invoice', {'amount':'600'})
        self.page.locator('#invoice button').click()
        invoice = self.page.locator('#rows tr').filter(has_text='V82-CREANCE')
        expect(invoice).to_contain_text('600')
        expect(invoice).to_contain_text('En retard')
        totals = self.page.locator('#totals tr').filter(has_text='EUR')
        amounts(totals,{1:'600',2:'0',3:'0',4:'600'})
        self.page.get_by_role('searchbox',name='Rechercher une créance',exact=True).fill('inexistante')
        self.page.get_by_role('form',name='Filtres des créances').get_by_role('button',name='Rechercher').click()
        expect(self.page.locator('#rows tr')).to_have_count(0)
        amounts(totals,{1:'600',2:'0',3:'0',4:'600'})
        self.page.get_by_role('searchbox',name='Rechercher une créance',exact=True).fill('v82-creance')
        self.page.get_by_label('Statut des créances').select_option('')
        self.page.get_by_role('form',name='Filtres des créances').get_by_role('button',name='Rechercher').click()
        expect(invoice).to_be_visible()
        payment_choice = self.page.locator('#payment-invoice')
        payment_choice.select_option(index=1)
        selected_invoice = payment_choice.input_value()
        with self.page.expect_response(lambda r: '/api/admin/billing?' in r.url and r.status==200):
            self.page.get_by_role('form',name='Filtres des créances').get_by_role('button',name='Rechercher').click()
        expect(invoice).to_be_visible()
        expect(payment_choice).to_have_value(selected_invoice)

        def payment(reference, amount):
            self.page.locator('#payment-invoice').select_option(index=1)
            fill('#payment', {'reference':reference,'amount':amount,'paid_date':'2020-02-01'})
            self.page.locator('#payment button').click()

        payment('V82-PAY1','200')
        expect(invoice.locator('td').nth(2)).to_contain_text('200')
        amounts(totals,{1:'600',3:'200',4:'400'})
        payment('V82-OVERPAY','401')
        expect(self.page.locator('#notice')).to_contain_text('Paiement supérieur au solde')
        amounts(totals,{3:'200',4:'400'})
        payment('V82-PAY2','400')
        expect(invoice).to_contain_text('Soldée')
        amounts(totals,{1:'600',3:'600',4:'0'})
        expect(self.page.locator('#payment-invoice option')).to_have_count(1)
        self.page.locator('#expense [name=currency]').select_option('EUR')
        self.page.locator('#expense-mission').select_option(label='Client V81 fictif / Audit navigateur V81 (EUR)')
        fill('#expense', {'reference':'V82-DEP','amount':'425','paid_date':'2020-02-01','description':'Décaissement consultant fictif'})
        self.page.locator('#expense button').click()
        expect(self.page.locator('#expense-rows')).to_contain_text('V82-DEP')
        cash = self.page.locator('#cash-rows tr').filter(has_text='EUR')
        amounts(cash,{1:'600',2:'425',3:'175'})
        expense_search=self.page.get_by_role('searchbox',name='Rechercher un décaissement',exact=True)
        expense_search.fill('introuvable-v114')
        expect(self.page.locator('#expense-rows tr')).to_have_count(0)
        amounts(cash,{1:'600',2:'425',3:'175'})
        expense_search.fill('v82-dep')
        expect(self.page.locator('#expense-rows')).to_contain_text('V82-DEP')
        expense_search.fill('')
        logout()

        activate_mfa('direction.v82','DIRECTION')
        module('direction')
        self.page.locator('#control-currency').select_option('EUR')
        self.page.locator('#control-search').fill('Client V81 fictif')
        client = self.page.get_by_role('region',name='Rentabilité par client',exact=True).locator('tbody tr').filter(has_text='Client V81 fictif')
        expect(client).to_have_count(1)
        # Two identifier columns then the published metrics in their documented order.
        amounts(client,{4:'600',5:'425',6:'175',11:'600',12:'0',16:'175'})
        self.page.locator('#control-export-table').select_option('1')
        with self.page.expect_download() as download:
            self.page.locator('#control-export').click()
        self.assertEqual(download.value.suggested_filename,'dsig-pilotage-clients.csv')
        self.assertIn('Client V81 fictif',Path(download.value.path()).read_text(encoding='utf-8-sig'))
        logout()
        self.assertEqual(self.errors, [])

    def test_fixed_price_milestones_and_budget_reconciliation(self):
        from datetime import date, timedelta
        from decimal import Decimal
        profile = self.seed('/api/admin/consultants', {'name':'Consultant V83 fictif','email':'v83@example.invalid','role':'Data Engineer','skills':'Python','location':'Guinée','experience':'5','availability':'Immédiate','notes':'','status':'DISPONIBLE'})
        opportunity = self.seed('/api/admin/crm', {'company':'Client V83 fictif','contact':'Contact fictif','email':'client83@example.invalid','title':'Forfait V83','mode':'FORFAIT','skills':'Python','consultant_id':'','next_action':'','followup':'','notes':'','status':'QUALIFIE'})
        quote = self.seed('/api/admin/quotes', {'opportunity_id':opportunity['id'],'title':'Livraison V83','scope':'Livrable fictif','mode':'FORFAIT','currency':'EUR','days':'5','rate':'0','daily_cost':'100','expenses':'0','fixed_price':'1000','status':'PROPOSE','valid_until':'2099-01-01','terms':'Recette fictive'})
        route = '/api/admin/quotes/'+quote['id']
        for action in ('TRANSMIS','ACCEPTE'):
            response = self.context.request.post(route+'/transmission',data={'version':1,'action':action,'evidence':'Preuve fictive V83'},headers={'Authorization':'Bearer '+server.ADMIN_TOKEN})
            self.assertEqual(response.status,200,response.text())
        self.seed(route+'/contract',{'version':2,'reference':'V83-CONTRAT','signed_date':'2020-01-01','evidence':'Signature fictive'})
        mission = self.seed('/api/admin/missions',{'quote_id':quote['id'],'consultant_id':profile['id'],'contract_ref':'V83-CONTRAT','start_date':'2020-01-01','end_date':'2020-01-31'})
        self.activate('comptable.v83','COMPTABLE')
        expect(self.page.locator('#modules a')).to_have_count(0)
        self.page.locator('#mfa-setup [name=password]').fill(self.password)
        self.page.locator('#mfa-setup button').click()
        expect(self.page.locator('#mfa-pending')).to_be_visible()
        secret = self.page.locator('#secret').input_value()
        self.page.locator('#mfa-confirm [name=code]').fill(server.authentication.totp(secret, int(time.time())//30))
        self.page.locator('#mfa-confirm button').click()
        expect(self.page.locator('#recovery')).to_be_visible()
        code = self.page.locator('#recovery-codes').inner_text().splitlines()[0]
        self.page.locator('#dismiss-recovery').click()
        self.login('comptable.v83',code)
        self.page.locator('#modules a[href="billing.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()

        def fill(form, values):
            for name, value in values.items():
                self.page.locator(f'{form} [name={name}]').fill(value)
        def select_mission(selector):
            self.page.locator(selector).select_option(mission['id'])
        def amount_at(row,index,value):
            cell=row.locator('td').nth(index)
            expect(cell).to_be_visible()
            self.assertEqual(Decimal(cell.inner_text()),Decimal(value))
        due=(date.today()+timedelta(days=10)).isoformat()
        select_mission('#milestone-mission')
        fill('#milestone',{'title':'Livrable initial V83','amount':'1001'})
        self.page.locator('#milestone button').click()
        expect(self.page.locator('#notice')).to_contain_text('Montant supérieur au forfait')
        fill('#milestone',{'amount':'600'})
        self.page.locator('#milestone button').click()
        milestone=self.page.locator('#milestone-rows tr').filter(has_text='Livrable initial V83')
        expect(milestone).to_contain_text('PREVU')
        # The success notice is written after the list reload: wait for it so it cannot overwrite the next refusal.
        expect(self.page.locator('#notice')).to_contain_text('Enregistrement effectué')

        select_mission('#invoice-mission')
        fill('#invoice',{'reference':'V83-CREANCE','amount':'600','due_date':due})
        self.page.locator('#invoice button').click()
        expect(self.page.locator('#notice')).to_contain_text('Montant supérieur au disponible facturable validé')
        expect(self.page.locator('#rows tr')).to_have_count(0)
        self.page.once('dialog',lambda dialog: dialog.accept())
        milestone.get_by_role('button',name='Valider',exact=True).click()
        expect(milestone).to_contain_text('VALIDE')
        expect(milestone.get_by_role('button',name='Valider',exact=True)).to_have_count(0)
        self.page.locator('#invoice button').click()
        expect(self.page.locator('#rows')).to_contain_text('V83-CREANCE')
        # Wait for the invoice reload and its final notice before starting another mutation.
        expect(self.page.locator('#notice')).to_contain_text('Enregistrement effectué')

        select_mission('#schedule-mission')
        fill('#schedule',{'label':'Échéance V83','amount':'600','due_date':due})
        self.page.locator('#schedule button').click()
        schedule=self.page.locator('#schedule-rows tr').filter(has_text='Échéance V83')
        expect(schedule).to_contain_text('PREVU')
        # A visible row can precede completion of the asynchronous reload.
        expect(self.page.locator('#notice')).to_contain_text('Échéance planifiée')
        schedule.get_by_label('Référence créance').fill('INCONNUE')
        schedule.get_by_role('button',name='Rapprocher').click()
        expect(self.page.locator('#notice')).to_contain_text('Créance absente ou montant différent')
        schedule.get_by_label('Référence créance').fill('V83-CREANCE')
        schedule.get_by_role('button',name='Rapprocher').click()
        expect(schedule).to_contain_text('RAPPROCHE / V83-CREANCE')

        self.page.locator('#planned-expense [name=currency]').select_option('EUR')
        fill('#planned-expense',{'reference':'V83-BUDGET','amount':'250','due_date':due,'description':'Budget consultant fictif'})
        self.page.locator('#planned-expense button').click()
        budget=self.page.locator('#budget-rows tr').filter(has_text='V83-BUDGET')
        expect(budget).to_contain_text('PREVU')
        expect(self.page.locator('#notice')).to_contain_text('Dépense planifiée')
        forecast=self.page.locator('#forecast-rows tr').filter(has_text='EUR')
        amount_at(forecast,9,'250')
        self.page.locator('#expense [name=currency]').select_option('EUR')
        select_mission('#expense-mission')
        fill('#expense',{'reference':'V83-DEP','amount':'250','paid_date':date.today().isoformat(),'description':'Décaissement fictif'})
        self.page.locator('#expense button').click()
        expect(self.page.locator('#notice')).to_contain_text('Décaissement enregistré')
        budget.get_by_label('Référence décaissement').fill('V83-DEP')
        budget.get_by_role('button',name='Rapprocher').click()
        expect(budget).to_contain_text('RAPPROCHE / V83-DEP')
        # Refresh explicitly so asynchronous forecast updates cannot race the assertions.
        self.page.reload()
        expect(self.page.locator('#workspace')).to_be_visible()
        amount_at(forecast,8,'250')
        amount_at(forecast,9,'0')
        amount_at(forecast,5,'0')
        self.page.goto('/connexion.html')
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#logout').click()
        expect(self.page.locator('#login')).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_recruitment_consultant_and_private_document_lifecycle(self):
        import antivirus
        from datetime import date
        self.page.goto('/')
        for name,value in {'nom':'Candidat V85 fictif','org':'Indépendant','email':'candidat85@example.invalid','message':'Candidature fictive Data Engineer'}.items():
            self.page.locator(f'#request [name={name}]').fill(value)
        self.page.locator('#need').select_option(label='Candidature spontanée')
        self.page.locator('#request [name=consent]').check()
        self.page.locator('#request [type=submit]').click()
        expect(self.page.locator('#request-status')).to_contain_text('Demande enregistrée localement')
        self.activate('rh.v85','RH')
        self.page.locator('#modules a[href="recruitment.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        candidate=self.page.locator('#rows section').filter(has_text='Candidat V85 fictif')
        candidate.locator('[name=role]').fill('Data Engineer')
        candidate.locator('[name=skills]').fill('Python, Snowflake')
        candidate.get_by_role('button',name='Qualifier dans le vivier').click()
        expect(candidate).to_contain_text('Profil qualifié')
        expect(candidate.get_by_role('button',name='Qualifier dans le vivier')).to_have_count(0)
        self.page.locator('#filter [name=state]').select_option('PENDING')
        self.page.locator('#filter button').click()
        expect(self.page.locator('#rows')).to_contain_text('Aucune candidature')
        self.page.locator('#filter [name=state]').select_option('QUALIFIED')
        self.page.locator('#filter [name=q]').fill('Candidat V85')
        self.page.locator('#filter button').click()
        expect(candidate).to_contain_text('Profil qualifié')
        response=self.context.request.get('/api/admin/recruitment',headers={'Authorization':'Bearer session'})
        self.assertEqual(response.status,200)
        cid=response.json()['items'][0]['consultant_id']
        candidate.get_by_role('link',name='Profil qualifié — ouvrir le vivier').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        profile=self.page.locator('#rows tr').filter(has_text='Candidat V85 fictif')
        expect(profile).to_contain_text('À qualifier')
        profile.get_by_role('button',name='Modifier').click()
        expect(self.page.locator('#editor [name=email]')).to_have_value('candidat85@example.invalid')
        self.page.locator('#editor [name=location]').fill('Guinée')
        self.page.locator('#editor [name=experience]').fill('5')
        self.page.locator('#editor [name=availability]').fill('Immédiate')
        self.page.locator('#editor [name=status]').select_option('DISPONIBLE')
        self.page.locator('#save').click()
        expect(profile).to_contain_text('Disponible')
        expect(profile).to_contain_text('Snowflake')
        expect(self.page.locator('#rows tr')).to_have_count(1)
        self.page.goto('/documents.html')
        expect(self.page.locator('#notice')).to_contain_text('Permission insuffisante')
        expect(self.page.locator('#workspace')).to_be_hidden()
        self.page.goto('/connexion.html')
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#logout').click()
        expect(self.page.locator('#login')).to_be_visible()

        self.activate('admin.v85','ADMIN')
        expect(self.page.locator('#modules a')).to_have_count(0)
        self.page.locator('#mfa-setup [name=password]').fill(self.password)
        self.page.locator('#mfa-setup button').click()
        expect(self.page.locator('#mfa-pending')).to_be_visible()
        secret=self.page.locator('#secret').input_value()
        self.page.locator('#mfa-confirm [name=code]').fill(server.authentication.totp(secret,int(time.time())//30))
        self.page.locator('#mfa-confirm button').click()
        expect(self.page.locator('#recovery')).to_be_visible()
        code=self.page.locator('#recovery-codes').inner_text().splitlines()[0]
        self.page.locator('#dismiss-recovery').click()
        self.login('admin.v85',code)
        self.page.locator('#modules a[href="accounts.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#create [name=username]').fill('consultant.v85')
        self.page.locator('#create [name=role]').select_option('CONSULTANT')
        expect(self.page.locator('#consultant-id option')).to_have_count(2)
        self.page.locator('#consultant-id').select_option(cid)
        self.page.locator('#create button[type=submit]').click()
        expect(self.page.locator('#notice')).to_have_text('Compte créé.')
        consultant_key=self.page.locator('#key').input_value()
        self.page.locator('#clear-key').click()
        self.page.goto('/connexion.html')
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#modules a[href="documents.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        raw1=b'%PDF-1.4\nSynthetic CV V85 version 1\n%%EOF'
        raw2=b'%PDF-1.4\nSynthetic CV V85 version 2\n%%EOF'
        editor=self.page.locator('#editor')
        def attach(raw):
            editor.locator('[name=pdf]').set_input_files({'name':'cv-fictif.pdf','mimeType':'application/pdf','buffer':raw})
        editor.locator('[name=category]').select_option('CV')
        editor.locator('[name=entity_id]').fill(cid)
        editor.locator('[name=title]').fill('CV V85 fictif')
        editor.locator('[name=review_date]').fill(date.today().isoformat())
        attach(raw1)
        with patch.dict(os.environ,{'DSIG_DOCUMENT_KEY':Fernet.generate_key().decode(),'DSIG_DOCUMENT_PREVIOUS_KEY':'','DSIG_CLAMD_SOCKET':''}):
            # Real fail-closed unavailable path; no ClamAV daemon required by browser CI.
            self.page.locator('#save').click()
            expect(self.page.locator('#notice')).to_contain_text('Contrôle antivirus indisponible')
            expect(self.page.locator('#rows tr')).to_have_count(0)
            with patch('antivirus.scan',side_effect=antivirus.Infected):
                self.page.locator('#save').click()
                expect(self.page.locator('#notice')).to_contain_text('Document refusé par le contrôle antivirus')
                expect(self.page.locator('#rows tr')).to_have_count(0)
            # Simulate a clean scan only at the scanner boundary in this test fixture.
            with patch('antivirus.scan') as scan:
                self.page.locator('#save').click()
                first=self.page.locator('#rows tr').filter(has_text='v1 (actuelle)')
                expect(first).to_contain_text('CV V85 fictif')
                expect(first).to_contain_text('à revoir')
                first.locator('.row-actions summary').click()
                first.get_by_role('button',name='Nouvelle version').click()
                expect(editor.locator('[name=entity_id]')).to_have_value(cid)
                attach(raw2)
                self.page.locator('#save').click()
                current=self.page.locator('#rows tr').filter(has_text='v2 (actuelle)')
                expect(current).to_contain_text('CV V85 fictif')
                expect(self.page.locator('#rows tr').filter(has_text='v1 (historique)')).to_have_count(1)
                expect(self.page.locator('#rows tr')).to_have_count(2)
                with self.page.expect_download() as download:
                    current.locator('.row-actions summary').click()
                    current.get_by_role('button',name='Télécharger').click()
                self.assertEqual(Path(download.value.path()).read_bytes(),raw2)
                self.assertEqual(scan.call_count,3)
            response=self.context.request.get('/api/admin/documents',headers={'Authorization':'Bearer session'})
            self.assertEqual(response.status,200)
            items=response.json()['items']
            self.assertEqual(len(items),2)
            self.assertNotIn('ciphertext',response.text())
            with server.connect() as db:
                encrypted=[row[0] for row in db.execute('SELECT ciphertext FROM documents')]
                self.assertEqual(len(encrypted),2)
                self.assertTrue(all(raw1 not in item and raw2 not in item for item in encrypted))
            current_id=next(item['id'] for item in items if item['current'])
            self.page.goto('/connexion.html')
            expect(self.page.locator('#workspace')).to_be_visible()
            self.page.locator('#logout').click()
            expect(self.page.locator('#login')).to_be_visible()
            self.assertEqual(self.context.request.get('/api/admin/documents/'+current_id).status,401)
        opportunity=self.seed('/api/admin/crm',{'company':'Client V93 fictif','contact':'Contact fictif','email':'client93@example.invalid','title':'Mission RH V93','mode':'REGIE','skills':'Python','consultant_id':'','next_action':'','followup':'','notes':'','status':'QUALIFIE'})
        quote=self.seed('/api/admin/quotes',{'opportunity_id':opportunity['id'],'title':'Mission RH V93','scope':'Prestation fictive','mode':'REGIE','currency':'EUR','days':'5','rate':'600','daily_cost':'400','expenses':'0','fixed_price':'0','status':'PROPOSE','valid_until':'2099-01-01','terms':'Recette fictive'})
        route='/api/admin/quotes/'+quote['id']
        for action in ('TRANSMIS','ACCEPTE'):
            response=self.context.request.post(route+'/transmission',data={'version':1,'action':action,'evidence':'Preuve fictive V93'},headers={'Authorization':'Bearer '+server.ADMIN_TOKEN})
            self.assertEqual(response.status,200,response.text())
        self.seed(route+'/contract',{'version':2,'reference':'V93-CONTRAT','signed_date':'2020-01-01','evidence':'Signature fictive'})
        # Independent fictitious actors share the isolated loopback IP; keep the
        # production rate limiter intact and reset only the test fixture.
        server.authentication.ATTEMPTS.clear()
        self.activate('projet.v93','PROJET')
        self.page.locator('#modules a[href="missions.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#quote').select_option(quote['id'])
        self.page.locator('#consultant').select_option(cid)
        self.page.locator('#mission [name=start_date]').fill('2020-01-01')
        self.page.locator('#mission [name=end_date]').fill('2020-01-31')
        self.page.locator('#mission button:not([type])').click()
        expect(self.page.locator('#rows')).to_contain_text('Mission RH V93')
        self.page.goto('/connexion.html')
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#logout').click()
        expect(self.page.locator('#login')).to_be_visible()
        server.authentication.ATTEMPTS.clear()
        for name,value in {'username':'consultant.v85','key':consultant_key,'password':self.password}.items():
            self.page.locator(f'#activate [name={name}]').fill(value)
        self.page.locator('#activate button').click()
        expect(self.page.locator('#notice')).to_contain_text('Activation effectuée')
        self.login('consultant.v85')
        self.page.locator('#modules a[href="my-activity.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        expect(self.page.locator('#mission option')).to_have_count(2)
        self.page.locator('#mission').select_option(label='Mission RH V93 (REGIE)')
        for name,value in {'work_date':'2020-01-08','worked':'1','billable':'1','expenses':'0','description':'CRA recrutement V93'}.items():
            self.page.locator(f'#cra [name={name}]').fill(value)
        self.page.locator('#cra button').click()
        expect(self.page.locator('#rows')).to_contain_text('SOUMIS')
        self.assertEqual(self.errors, [])

    def test_tender_requirement_matrix(self):
        from test_business_routes import BusinessServer
        from test_tender_requirements import TEXT
        api = BusinessServer(self)
        tender = api.ok('POST', '/api/admin/tenders', dict(title='SI fictif', client='Ministère fictif', reference='DAO-2027-04',
                        deadline='2027-03-20', owner='', notes='', currency='EUR', budget='1000', stage='PREPARATION'), status=201)['id']
        self.page.goto(api.origin + '/tenders.html')
        self.page.locator('#token').fill(api.admin_token)
        self.page.locator('#login-form button').click()
        self.page.get_by_role('button', name='Exigences : SI fictif').click()
        panel, notice = self.page.locator('#requirements'), self.page.locator('#requirements-notice')
        expect(panel).to_contain_text('Aucune exigence enregistrée')
        panel.locator('#extract textarea').fill(TEXT)
        panel.get_by_role('button', name='Repérer les exigences').click()
        expect(notice).to_contain_text('6 exigence(s) repérée(s)')
        expect(panel.locator('#inconsistencies')).to_contain_text('2027-03-15')
        panel.locator('#proposal-list label').filter(has_text='Plaquette').locator('input').uncheck()
        panel.get_by_role('button', name='Ajouter la sélection').click()
        expect(notice).to_contain_text('5 exigence(s) ajoutée(s)')
        expect(panel.locator('#requirements-missing')).to_contain_text('Pièces obligatoires manquantes (3)')
        panel.get_by_label('Évaluation : Copie du RCCM').select_option('CONFORME')
        panel.get_by_role('button', name='Valider : Copie du RCCM').click()
        expect(notice).to_contain_text('Indiquez la justification')
        panel.get_by_label('Justification : Copie du RCCM').fill('=Pièce 4')
        panel.get_by_role('button', name='Valider : Copie du RCCM').click()
        expect(notice).to_contain_text('Évaluation enregistrée')
        expect(panel.locator('#requirements-missing')).to_contain_text('Pièces obligatoires manquantes (2)')
        with self.page.expect_download() as download:
            panel.get_by_role('button', name='Exporter en CSV').click()
        text = Path(download.value.path()).read_text(encoding='utf-8-sig')
        self.assertIn('"Copie du RCCM";"Pièce à fournir";"Oui";"Conforme";"\'=Pièce 4"', text)
        self.page.set_viewport_size({'width': 360, 'height': 800})
        # On a phone every field is reachable without scrolling the table sideways.
        self.assertFalse(self.page.evaluate("(e=>e.scrollWidth>e.clientWidth+1)(document.querySelector('#requirements .table-wrap'))"))
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth>innerWidth+1'))
        if os.environ.get('DSIG_SHOTS'):
            panel.screenshot(path=f"{os.environ['DSIG_SHOTS']}/exigences-360.png")
        self.page.set_viewport_size({'width': 1280, 'height': 900})
        if os.environ.get('DSIG_SHOTS'):
            panel.screenshot(path=f"{os.environ['DSIG_SHOTS']}/exigences-1280.png")
        # The same from a PDF: each proposal names its page, and a page without text is announced.
        from test_tender_pdf import PAGES, pdf
        panel.get_by_role('button', name='Repérer les exigences').click()
        expect(notice).to_contain_text('Choisissez un PDF ou collez le texte')
        panel.locator('#extract [name=pdf]').set_input_files({'name': 'dao.pdf', 'mimeType': 'application/pdf', 'buffer': pdf(PAGES)})
        panel.get_by_role('button', name='Repérer les exigences').click()
        expect(notice).to_contain_text('3 exigence(s) repérée(s)', timeout=30000)
        expect(panel.locator('#inconsistencies')).to_contain_text('à lire dans le document : page 3')
        for label in ('Attestation', 'Copie du RCCM'):
            panel.locator('#proposal-list label').filter(has_text=label).locator('input').uncheck()
        if os.environ.get('DSIG_SHOTS'):
            panel.screenshot(path=f"{os.environ['DSIG_SHOTS']}/exigences-pdf-1280.png")
        panel.get_by_role('button', name='Ajouter la sélection').click()
        expect(notice).to_contain_text('1 exigence(s) ajoutée(s)')
        expect(panel.locator('#requirement-rows')).to_contain_text('page 4')
        panel.get_by_role('button', name='Fermer').click()
        expect(panel).to_be_hidden()
        expect(self.page.get_by_role('button', name='Exigences : SI fictif')).to_be_focused()
        # DIRECTION reads the matrix without any way to change it.
        direction = api.session('DIRECTION')
        self.assertFalse(api.ok('GET', f'/api/admin/tenders/{tender}/requirements', session=direction)['can_write'])
        reader = self.page.context.browser.new_context()
        self.addCleanup(reader.close)
        reader.add_cookies([{'name': 'dsig_session', 'value': direction, 'url': api.origin}])
        page = reader.new_page()
        page.goto(api.origin + '/tenders.html')
        page.get_by_role('button', name='Exigences : SI fictif').click()
        expect(page.locator('#requirement-rows tr')).to_have_count(6)
        expect(page.locator('#extract')).to_be_hidden()
        expect(page.locator('#requirement-rows button:visible')).to_have_count(0)
        self.assertEqual(self.errors, [])

    def test_tender_pipeline_and_appointment_conflicts(self):
        opportunity = self.seed('/api/admin/crm', {'company':'Client V86 fictif','contact':'Contact fictif','email':'v86@example.invalid','title':'Mission V86','mode':'CONSEIL','skills':'Data','consultant_id':'','next_action':'','followup':'','notes':'','status':'QUALIFIE'})
        self.activate('commercial.v86', 'COMMERCIAL')
        self.page.locator('#modules a[href="tenders.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        values = {'title':'Appel V86 fictif','client':'Client V86 fictif','reference':'AO-V86','deadline':'2020-01-01','owner':'Commercial fictif','notes':'Qualification fictive','budget':'1250.50'}
        for name, value in values.items():
            self.page.locator(f'#editor [name={name}]').fill(value)
        self.page.locator('#editor [name=currency]').select_option('EUR')
        self.page.locator('#editor-stage').select_option('QUALIFICATION')
        self.page.locator('#save').click()
        expect(self.page.locator('#notice')).to_have_text('Dossier enregistré.')
        row = self.page.locator('#rows tr').filter(has_text='AO-V86')
        expect(row).to_contain_text('échue')
        expect(row).to_contain_text('1250.50 EUR')
        headers = {'Authorization':'Bearer session', 'Origin':self.url}
        endpoint = '/api/admin/tenders'
        saved = self.context.request.get(endpoint, headers=headers).json()['items'][0]
        row.get_by_role('button', name='Modifier').click()
        self.page.locator('#editor-stage').select_option('GO')
        self.page.locator('#save').click()
        expect(row).to_contain_text('Go')
        stale = dict(values, currency='EUR', stage='PERDU', version=saved['version'])
        response = self.context.request.patch(endpoint+'/'+saved['id'], headers=headers, data=stale)
        self.assertEqual(response.status, 409, response.text())
        self.page.locator('#stage').select_option('PERDU')
        self.page.locator('#filter button').click()
        expect(self.page.locator('#rows')).to_contain_text('Aucun dossier.')
        self.page.locator('#stage').select_option('GO')
        self.page.locator('#search').fill('AO-V86')
        self.page.locator('#filter button').click()
        expect(row).to_contain_text('Go')
        self.page.goto('/appointments.html')
        expect(self.page.locator('#workspace')).to_be_visible()
        expect(self.page.locator('#editor')).to_be_visible()

        def schedule(title, starts, ends):
            self.page.locator('#editor [name=opportunity_id]').select_option(opportunity['id'])
            for name, value in {'title':title,'starts':starts,'ends':ends}.items():
                self.page.locator(f'#editor [name={name}]').fill(value)
            self.page.locator('#editor button').click()

        schedule('Réunion V86', '2099-05-01T09:00', '2099-05-01T10:00')
        expect(self.page.locator('#notice')).to_have_text('Rendez-vous planifié.')
        meeting = self.page.locator('#rows section').filter(has_text='Réunion V86')
        expect(meeting).to_contain_text('PLANIFIE')
        schedule('Conflit V86', '2099-05-01T09:30', '2099-05-01T10:30')
        expect(self.page.locator('#notice')).to_contain_text('Créneau occupé')
        expect(self.page.locator('#rows')).not_to_contain_text('Conflit V86')
        schedule('Adjacent V86', '2099-05-01T10:00', '2099-05-01T11:00')
        adjacent = self.page.locator('#rows section').filter(has_text='Adjacent V86')
        expect(adjacent).to_contain_text('PLANIFIE')
        adjacent.get_by_role('button',name='Annuler').click()
        expect(adjacent).to_contain_text('ANNULE')
        expect(adjacent.get_by_role('button')).to_have_count(0)
        schedule('Créneau libéré V86', '2099-05-01T10:00', '2099-05-01T11:00')
        expect(self.page.locator('#rows')).to_contain_text('Créneau libéré V86')
        meeting.get_by_role('button',name='Terminer').click()
        expect(meeting).to_contain_text('TERMINE')
        expect(meeting.get_by_role('button')).to_have_count(0)
        appointments = self.context.request.get('/api/admin/crm/appointments', headers=headers).json()['items']
        finished = next(a for a in appointments if a['title']=='Réunion V86')
        self.assertEqual([event['status'] for event in finished['history']], ['PLANIFIE','TERMINE'])
        self.assertEqual(finished['opportunity_id'], opportunity['id'])
        self.assertEqual(finished['starts'], '2099-05-01T09:00:00+00:00')
        response = self.context.request.patch('/api/admin/crm/appointments/'+finished['id'], headers=headers, data={'status':'ANNULE','version':1})
        self.assertEqual(response.status, 409, response.text())
        with server.connect() as db:
            events = db.execute('SELECT stage,version FROM tender_events WHERE tender_id=? ORDER BY id',(saved['id'],)).fetchall()
            self.assertEqual([tuple(event) for event in events], [('QUALIFICATION',1),('GO',2)])
        self.assertEqual(self.errors, [])

    def test_english_parity_and_intake(self):
        self.page.goto('/')
        styles = self.page.locator('link[rel=stylesheet]').evaluate_all('(links) => links.map(x => x.getAttribute("href"))')
        sections = self.page.locator('main section[id]').evaluate_all('(nodes) => nodes.map(x => x.id)')
        for width in (390, 1440):
            self.page.set_viewport_size({'width': width, 'height': 900})
            self.page.goto('/en.html')
            self.assertEqual(self.page.locator('link[rel=stylesheet]').evaluate_all('(links) => links.map(x => x.getAttribute("href"))'), styles)
            self.assertEqual(self.page.locator('main section[id]').evaluate_all('(nodes) => nodes.map(x => x.id)'), sections)
            expect(self.page.locator('#expertise-groups article')).to_have_count(29)
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        self.page.get_by_role('heading', name='Cybersecurity audit & GRC', exact=True).locator('..').get_by_role('link').click()
        expect(self.page.locator('#deliverables')).to_contain_text('Risk register')
        self.page.locator('#expertise-contact').click()
        expect(self.page.locator('#need')).to_have_value('Cybersécurité & résilience')
        expect(self.page.locator('#request [name=message]')).to_have_value('Expertise: Cybersecurity audit & GRC — ')
        for name, value in {'nom':'Fictitious English client','org':'Fictitious organisation','email':'en-qa@example.invalid','message':'English browser test request'}.items():
            self.page.locator(f'#request [name={name}]').fill(value)
        self.page.locator('#request [name=consent]').check()
        self.page.locator('#request [type=submit]').click()
        expect(self.page.locator('#request-status')).to_contain_text('Request recorded locally. Reference:')
        response = self.context.request.get('/api/admin/requests', headers={'Authorization': 'Bearer '+server.ADMIN_TOKEN})
        self.assertEqual(response.status, 200)
        self.assertIn('English browser test request', response.text())
        self.page.locator('#contact a[href="privacy-en.html"]').click()
        expect(self.page.locator('h1')).to_have_text('Privacy and personal data')
        self.assertEqual(self.errors, [])

    def test_corporate_visual_identity(self):
        for path in ('/', '/en.html'):
            for width in (390, 1440):
                self.page.set_viewport_size({'width': width, 'height': 900})
                self.page.goto(path)
                for selector, color in (('.nav', 'rgb(8, 24, 47)'),
                                        ('.hero', 'rgb(8, 24, 47)'),
                                        ('.enterprise-footer', 'rgb(8, 24, 47)'),
                                        ('.technologies', 'rgb(243, 246, 250)')):
                    self.assertEqual(self.page.locator(selector).evaluate('(el) => getComputedStyle(el).backgroundColor'), color)
                expect(self.page.locator('#expertise-groups article')).to_have_count(29)
                self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        self.assertEqual(self.errors, [])

    def test_corporate_mega_menu(self):
        for path in ('/', '/en.html'):
            for width in (390, 1440):
                self.page.set_viewport_size({'width': width, 'height': 900})
                self.page.goto(path)
                if width == 390:
                    self.page.locator('#menu').click()
                details = self.page.locator('.corporate-mega')
                summary = details.locator('summary')
                summary.click()
                expect(details).to_have_attribute('open', '')
                expect(details.locator('.corporate-mega-panel a')).to_have_count(6)
                self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
                summary.press('Escape')
                expect(details).not_to_have_attribute('open', '')
                expect(summary).to_be_focused()
                summary.click()
                details.locator('a[href="#services"]').click()
                expect(details).not_to_have_attribute('open', '')
        self.assertEqual(self.errors, [])

    def test_mobile_navigation_and_accessibility(self):
        self.page.set_viewport_size({'width':390,'height':844})
        external=[]
        self.page.on('request',lambda request: external.append(request.url) if request.url.startswith(('http://','https://')) and not request.url.startswith(self.url+'/') else None)
        self.page.goto('/')
        self.page.keyboard.press('Tab')
        expect(self.page.locator('.skip-link')).to_be_focused()
        self.page.keyboard.press('Enter')
        expect(self.page.locator('#main')).to_be_focused()
        self.page.locator('#menu').click()
        expect(self.page.locator('#menu')).to_have_attribute('aria-expanded','true')
        self.page.keyboard.press('Escape')
        expect(self.page.locator('#menu')).to_have_attribute('aria-expanded','false')
        expect(self.page.locator('#menu')).to_be_focused()
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),392)
        self.page.goto('/connexion.html')
        expect(self.page.locator('#signin')).to_be_visible()
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),392)
        self.assertEqual(external,[])
        self.assertEqual(self.errors,[])

    def test_self_hosted_typography(self):
        for path in ('/', '/en.html', '/expertise.html', '/connexion.html'):
            for width in (390, 1440):
                self.page.set_viewport_size({'width': width, 'height': 900})
                self.page.goto(path)
                loaded = self.page.evaluate("""async () => {
                    await document.fonts.ready;
                    const faces = await document.fonts.load('400 16px "DSIG Open Sans"', 'École Guinée');
                    return faces.length > 0 && faces.every(face => face.status === 'loaded') &&
                        getComputedStyle(document.body).fontFamily.includes('DSIG Open Sans');
                }""")
                self.assertTrue(loaded, f'Font not loaded: {path} ({width}px)')
                self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), path)

    def test_cybersecurity_expertise_and_prefill(self):
        self.page.goto('/')
        expect(self.page.locator('#expertise-groups article')).to_have_count(29)
        expect(self.page.locator('#expertise-groups h3')).to_have_count(6)
        self.page.locator('article').filter(has=self.page.get_by_role('heading',name='Audit de cybersécurité & GRC',exact=True)).get_by_role('link').click()
        expect(self.page.locator('#deliverables')).to_contain_text('Registre des risques')
        self.page.locator('#expertise-contact').click()
        expect(self.page.locator('#need')).to_have_value('Cybersécurité & résilience')
        expect(self.page.locator('#request [name=message]')).to_have_value('Domaine : Audit de cybersécurité & GRC — ')
        self.assertEqual(self.errors, [])

    def test_logistics_expertise_bilingual(self):
        for path, label, detail in (('/', 'Logistique & transport', 'Cartographie des flux'),('/en.html', 'Logistics & transportation', 'Flow maps')):
            self.page.goto(path)
            expect(self.page.get_by_role('heading',name='Supply Chain Management',exact=True)).to_be_visible()
            self.page.locator('article').filter(has=self.page.get_by_role('heading',name=label,exact=True)).get_by_role('link').click()
            expect(self.page.locator('#deliverables')).to_contain_text(detail)
            self.page.locator('#expertise-contact').click()
            expect(self.page.locator('#need')).to_have_value('Conseil & expertise')
            expect(self.page.locator('#request [name=message]')).to_have_value(('Domaine : ' if path=='/' else 'Expertise: ')+label+' — ')
        self.assertEqual(self.errors, [])

    def test_saas_offer_draft(self):
        self.seed('/api/admin/crm',{'company':'Prospect SaaS V129','contact':'','email':'','title':'Cadrage','mode':'CONSEIL','skills':'','consultant_id':'','next_action':'','followup':'','notes':'','status':'PROSPECT'})
        self.page.goto('/crm.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        form=self.page.locator('#saas-form')
        form.locator('[name=product_id]').select_option('minefleet360')
        form.locator('[name=currency]').select_option('EUR')
        form.locator('[name=quantity]').fill('10')
        form.locator('[name=unit_price]').fill('25')
        draft=self.page.locator('#saas-offer-form')
        draft.locator('[name=search]').fill('Prospect SaaS V129')
        draft.get_by_role('button',name='Rechercher les opportunités').click()
        expect(draft.locator('[name=opportunity_id] option')).to_have_count(2)
        draft.locator('[name=opportunity_id]').select_option(index=1)
        draft.locator('[name=title]').fill('Brouillon V129')
        draft.locator('[name=valid_until]').fill('2099-01-01')
        draft.get_by_role('button',name='Enregistrer le brouillon SaaS').click()
        expect(self.page.locator('#saas-offer-notice')).to_contain_text('Brouillon SaaS enregistré')
        row=self.page.locator('#saas-offer-rows details').filter(has_text='Brouillon V129')
        row.locator('summary').click()
        expect(row).to_contain_text('3000.00 EUR')
        row.get_by_label('Décision commerciale').select_option('VALIDEE')
        row.get_by_label('Preuve de décision SaaS').fill('Validation fictive V130')
        self.page.once('dialog',lambda dialog:dialog.accept())
        row.get_by_role('button',name='Enregistrer la décision').click()
        expect(row.locator('summary')).to_contain_text('VALIDEE')
        row.locator('summary').click()
        expect(row).to_contain_text('Validation fictive V130')
        for decision in ('TRANSMISE','ACCEPTEE'):
            row.get_by_label('Décision commerciale').select_option(decision)
            row.get_by_label('Preuve de décision SaaS').fill('Preuve fictive '+decision)
            self.page.once('dialog',lambda dialog:dialog.accept())
            row.get_by_role('button',name='Enregistrer la décision').click()
            expect(row.locator('summary')).to_contain_text(decision)
            row.locator('summary').click()
        row.locator('[name=starts_on]').fill('2099-01-01')
        row.locator('[name=ends_on]').fill('2099-02-01')
        row.locator('[name=reference]').fill('Contrat fictif V131')
        self.page.once('dialog',lambda dialog:dialog.accept())
        row.get_by_role('button',name='Enregistrer l’abonnement').click()
        records=self.page.locator('#saas-subscription-rows')
        expect(records).to_contain_text('PLANIFIE')
        expect(self.page.locator('#saas-subscription-metrics')).to_contain_text('1 planifiés')
        self.page.get_by_label('État des abonnements SaaS').select_option('ACTIF')
        expect(records).to_contain_text('Aucun abonnement')
        self.page.get_by_label('État des abonnements SaaS').select_option('PLANIFIE')
        expect(records).to_contain_text('PLANIFIE')
        self.page.get_by_label('Rechercher un abonnement SaaS').fill('absent')
        expect(records).to_contain_text('Aucun abonnement')
        self.page.get_by_label('Rechercher un abonnement SaaS').fill('V131')
        expect(records).to_contain_text('PLANIFIE')
        records.locator(':scope > details > summary').click()
        expect(records.get_by_text('Historique des décisions (0)',exact=True)).to_be_visible()
        expect(self.page.locator('#saas-renewals')).to_contain_text('0 contrat(s)')
        records.get_by_role('button',name='Voir l’échéancier de facturation').click()
        expect(records).to_contain_text('0/1 échéances préparées')
        self.page.once('dialog',lambda dialog:dialog.accept())
        records.get_by_role('button',name='Préparer cette échéance').click()
        expect(records).to_contain_text('1/1 échéances préparées')
        from datetime import date
        day=date.today().isoformat()
        records.get_by_label('Référence de la facture émise').fill('FAC-REC-134')
        records.get_by_label('Date d’émission réelle').fill(day)
        records.get_by_label('Date limite de règlement').fill(day)
        records.get_by_label('Montant de taxe figurant sur la facture (0 si aucune)').fill('0')
        self.page.once('dialog',lambda dialog:dialog.accept())
        records.get_by_role('button',name='Rapprocher la facture').click()
        expect(records).to_contain_text('FAC-REC-134')
        records.get_by_label('Référence du règlement réel').fill('VIR-REC-134')
        records.get_by_label('Date réelle du règlement').fill(day)
        records.get_by_label('Montant reçu').fill('100')
        self.page.once('dialog',lambda dialog:dialog.accept())
        records.get_by_role('button',name='Enregistrer le règlement').click()
        expect(records).to_contain_text('PARTIELLE')
        self.page.goto('/billing.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#creances-saas')).to_contain_text('FAC-REC-134')
        self.page.get_by_label('Rechercher une créance SaaS').fill('absent')
        expect(self.page.locator('#creances-saas')).to_contain_text('0 facture(s)')
        self.page.get_by_label('Rechercher une créance SaaS').fill('FAC-REC-134')
        section=self.page.locator('#creances-saas')
        expect(section).to_contain_text('PARTIELLE')
        section.get_by_text('Historique et actions').click()
        section.get_by_label('Note de relance SaaS').fill('Relance fictive V136')
        self.page.once('dialog',lambda dialog:dialog.accept())
        section.get_by_role('button',name='Consigner une relance SaaS').click()
        expect(section).to_contain_text('Relance fictive V136')
        section.get_by_text('Historique et actions').click()
        section.get_by_label('Référence règlement SaaS').fill('VIR-REC-136')
        section.get_by_label('Date règlement SaaS').fill(day)
        section.get_by_label('Montant règlement SaaS').fill('150')
        self.page.once('dialog',lambda dialog:dialog.accept())
        section.get_by_role('button',name='Enregistrer règlement SaaS').click()
        expect(self.page.locator('#creances-saas')).to_contain_text('REGLEE')
        costs=self.page.locator('#rentabilite-saas')
        expect(costs).to_contain_text('MineFleet360')
        expect(costs).to_contain_text('250')
        expect(costs.get_by_role('button',name='Affecter le coût SaaS')).to_be_visible()
        expense=self.page.locator('#expense')
        for name,value in [('reference','DEP-REC-137'),('amount','100'),('paid_date',day),('description','Hébergement fictif')]:
            expense.locator('[name='+name+']').fill(value)
        expense.locator('[name=currency]').select_option('EUR')
        expense.locator('[name=category]').select_option('FONCTIONNEMENT')
        expense.get_by_role('button',name='Enregistrer le décaissement').click()
        expect(self.page.locator('#expense-rows')).to_contain_text('DEP-REC-137')
        costs.get_by_label('Référence du décaissement enregistré').fill('DEP-REC-137')
        costs.get_by_label('Produit SaaS').select_option('minefleet360')
        costs.get_by_label('Nature du coût').select_option('INFRASTRUCTURE')
        costs.get_by_label('Montant à affecter').fill('60')
        self.page.once('dialog',lambda dialog:dialog.accept())
        costs.get_by_role('button',name='Affecter le coût SaaS').click()
        expect(costs).to_contain_text('DEP-REC-137')
        expect(costs).to_contain_text('190.00')
        monthly=self.page.locator('#saas-monthly')
        monthly.get_by_label('Mois de début').fill(day[:7])
        monthly.get_by_label('Mois de fin').fill(day[:7])
        monthly.get_by_label('Produit SaaS mensuel').select_option('minefleet360')
        monthly.get_by_label('Devise mensuelle').select_option('EUR')
        monthly.get_by_role('button',name='Afficher la période').click()
        expect(monthly).to_contain_text('190.00')
        expect(monthly).to_contain_text('1 ligne(s)')
        expect(monthly.get_by_role('button',name='Exporter la période (CSV)')).to_be_enabled()
        monthly.get_by_label('Mois du budget').fill(day[:7])
        monthly.get_by_label('Produit du budget').select_option('minefleet360')
        monthly.get_by_label('Devise du budget').select_option('EUR')
        monthly.get_by_label('Objectif de facturation HT').fill('250')
        monthly.get_by_label('Budget de coûts').fill('50')
        self.page.once('dialog',lambda dialog:dialog.accept())
        monthly.get_by_role('button',name='Enregistrer le budget SaaS').click()
        expect(monthly.get_by_role('region',name='Performance mensuelle SaaS')).to_contain_text('Dépassement')
        costs.get_by_label('Rechercher une affectation SaaS').fill('absent')
        expect(costs).to_contain_text('0 affectation(s)')
        self.page.set_viewport_size({'width':390,'height':844})
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        self.assertEqual(self.errors,[])

    def test_saas_offer_change(self):
        import test_saas_changes as saas
        case = saas.OfferChangeTests('test_change_links_both_subscriptions_without_churn')
        case.setUp()
        self.addCleanup(case.doCleanups)
        api = case.api
        self.page.goto(api.origin + '/crm.html')
        self.page.locator('#token').fill(api.admin_token)
        self.page.locator('#login-form button').click()
        box = self.page.locator('#saas-subscription-rows > details').filter(has_text='Client SaaS').first
        box.locator('summary').first.click()
        box.get_by_role('button', name='Changer d’offre').click()
        expect(box).to_contain_text('Aucune offre acceptée disponible')
        case.offer(unit_price='250')
        box.get_by_role('button', name='Changer d’offre').click()
        box.get_by_role('button', name='Changer d’offre').click()
        expect(box.get_by_label('Nouvelle offre')).to_contain_text('MRR 250.00 EUR')
        box.get_by_label('Référence de l’avenant').fill('Avenant fictif')
        box.get_by_label('Justificatif de l’accord du client').fill('Accord fictif')
        self.page.set_viewport_size({'width': 360, 'height': 800})
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth>innerWidth+1'))
        if os.environ.get('DSIG_SHOTS'):
            box.screenshot(path=f"{os.environ['DSIG_SHOTS']}/changement-360.png")
        self.page.set_viewport_size({'width': 1280, 'height': 900})
        self.page.once('dialog', lambda dialog: dialog.accept())
        box.get_by_role('button', name='Enregistrer le changement').click()
        expect(self.page.locator('#saas-subscriptions')).to_contain_text('Changement d’offre enregistré')
        with api.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM saas_subscriptions').fetchone()[0], 2)
        self.assertEqual(self.errors, [])

    def test_saas_simulator(self):
        self.page.goto('/crm.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        form=self.page.locator('#saas-form')
        form.locator('[name=product_id]').select_option('minefleet360')
        form.locator('[name=currency]').select_option('EUR')
        for name,value in {'quantity':'10','unit_price':'25.50','options':'10','setup':'200','training':'100'}.items():
            form.locator('[name='+name+']').fill(value)
        form.get_by_role('button',name='Simuler les revenus').click()
        expect(self.page.locator('#saas-results')).to_contain_text('3480.00 EUR')
        form.locator('[name=cycle]').select_option('ANNUAL')
        expect(self.page.locator('#saas-results .count')).to_have_count(0)
        form.get_by_role('button',name='Simuler les revenus').click()
        expect(self.page.locator('#saas-results')).to_contain_text('22.08 EUR')
        form.get_by_role('button',name='Effacer la simulation').click()
        expect(self.page.locator('#saas-results .count')).to_have_count(0)
        self.page.set_viewport_size({'width':390,'height':844})
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        self.assertEqual(self.errors,[])

    def test_quote_templates(self):
        self.page.goto('/quotes.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        editor=self.page.locator('#editor')
        editor.locator('[name=rate]').fill('650')
        editor.locator('[name=currency]').select_option('EUR')
        self.page.locator('#proposal-template').select_option('SAAS')
        self.page.locator('#apply-template').click()
        expect(editor.locator('[name=scope]')).to_have_value(re.compile('.*Démonstration.*',re.DOTALL))
        expect(editor.locator('[name=rate]')).to_have_value('650')
        expect(editor.locator('[name=currency]')).to_have_value('EUR')
        self.page.locator('#proposal-template').select_option('FORFAIT')
        self.page.once('dialog',lambda dialog:dialog.dismiss())
        self.page.locator('#apply-template').click()
        expect(editor.locator('[name=title]')).to_have_value(re.compile('Cadrage de solution SaaS'))
        self.page.once('dialog',lambda dialog:dialog.accept())
        self.page.locator('#apply-template').click()
        expect(editor.locator('[name=title]')).to_have_value(re.compile('Projet au forfait'))
        self.page.locator('#cancel').click()
        expect(editor.locator('[name=scope]')).to_have_value('')
        expect(self.page.locator('#apply-template')).to_be_disabled()
        self.page.set_viewport_size({'width':390,'height':844})
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        self.assertEqual(self.errors, [])

    def test_ai_request_triage(self):
        """SIMULATED gateway and synthetic request: the suggestion prefills the follow-up, a person saves it."""
        import ai_request_triage
        from test_ai_request_triage import CATEGORY, answer
        from test_business_routes import BusinessServer
        from test_dsig_ai import FakeGateway, env as ai_env
        api, gateway = BusinessServer(self), FakeGateway()
        self.addCleanup(gateway.close)
        with api.db() as db, db:
            db.execute("INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES(?,?,?,?,?,?,?)",
                       ('0' * 8 + '-0000-4000-8000-' + '0' * 12, 'Awa Exemple', 'Société Fictive', 'awa@fictive.test', CATEGORY, '', 'Audit fictif'))

        def login():
            self.page.goto(api.origin + '/admin.html')
            self.page.locator('#token').fill(api.admin_token)
            self.page.locator('#login-form button').click()
            expect(self.page.locator('#rows')).to_contain_text('Société Fictive')
        login()
        expect(self.page.get_by_text('Aide au tri par IA')).to_have_count(0)
        gateway.responses.append((200, {'model': 'qwen3:1.7b', 'text': answer(priorite='HAUTE'), 'request_id': 'gw-1'}, {}))
        with patch.dict(os.environ, ai_env(DSIG_AI_GATEWAY_URL=gateway.url, DSIG_AI_FEATURES='request_triage', DSIG_ENV='REC')), \
                patch.object(ai_request_triage, 'BREAKER', ai_request_triage._Breaker()):
            login()
            self.page.get_by_text('Aide au tri par IA').click()
            self.page.get_by_role('button', name='Demander une suggestion').click()
            expect(self.page.locator('#rows')).to_contain_text('Suggestion générée par IA, à vérifier.', timeout=15000)
            for width in (360, 1440):
                self.page.set_viewport_size({'width': width, 'height': 900})
                self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth>innerWidth+1'), width)
                if os.environ.get('DSIG_SHOTS'):
                    self.page.screenshot(path=f"{os.environ['DSIG_SHOTS']}/triage-{width}.png", full_page=True)
            self.page.get_by_role('button', name='Valider et préremplir le suivi').click()
            expect(self.page.locator('#notice')).to_contain_text('Suivi prérempli')
            with api.db() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM request_workflow').fetchone()[0], 0)
            self.page.get_by_role('button', name='Enregistrer le suivi').click()
            expect(self.page.locator('#notice')).to_contain_text('Suivi enregistré')
        with api.db() as db:
            self.assertEqual(db.execute('SELECT priority FROM request_workflow').fetchone()[0], 'HAUTE')
        self.assertEqual(self.errors, [])

    def test_request_conversion_says_what_it_does(self):
        from test_business_routes import BusinessServer
        api=BusinessServer(self)
        form=dict(nom='Contact fictif',org='Client rattaché fictif',email='attach@example.invalid',besoin='Mission en régie',solution='',message='Fictif',consent=True,website='')
        for _ in range(2):
            rid=api.ok('POST','/api/requests',form,status=201)['id']
            api.ok('PATCH','/api/admin/requests/'+rid,dict(status='QUALIFIEE',previous='NOUVELLE'))
        with api.db() as db, db:db.execute("UPDATE opportunities SET status='PROPOSITION'")
        self.page.goto(api.origin+'/admin.html')
        self.page.locator('#token').fill(api.admin_token)
        self.page.locator('#login-form button, #form button').first.click()
        row=self.page.locator('#rows tr').first
        expect(row).to_contain_text('L’opportunité existante garde son statut. Aucune deuxième opportunité.')
        for width in (360,1440):
            self.page.set_viewport_size({'width':width,'height':900})
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth'),width)
        row.get_by_role('button',name='Rattacher à l’opportunité CRM').click()
        expect(self.page.locator('#rows tr').first).to_contain_text('Opportunité CRM : Mission en régie · PROPOSITION')
        with api.db() as db:self.assertEqual(db.execute('SELECT count(*) FROM opportunities').fetchone()[0],1)
        self.assertEqual(self.errors, [])

    def test_crm_prospect_conversion(self):
        org = self.seed('/api/admin/crm/organizations', {'name':'Prospect V126 fictif','kind':'PROSPECT','country':'Guinée','notes':'Historique'})
        opportunity = {'company':'Prospect V126 fictif','contact':'','email':'','title':'Mission V126','mode':'CONSEIL','skills':'','consultant_id':'','next_action':'','followup':'','notes':'','status':'GAGNE','organization_id':org['id']}
        self.seed('/api/admin/crm', opportunity)
        self.page.goto('/crm.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        row = self.page.locator('#org-rows tr').filter(has_text='Prospect V126 fictif')
        expect(row).to_contain_text('1 gagnée(s)')
        self.page.once('dialog', lambda dialog: dialog.accept())
        row.get_by_role('button', name='Convertir en client').click()
        expect(row).to_contain_text('CLIENT')
        expect(row.get_by_role('button', name='Convertir en client')).to_have_count(0)
        expect(self.page.locator('#org-notice')).to_contain_text('Historique conservé')
        self.assertEqual(self.errors, [])

    def test_support_conversation_journey(self):
        """Request, question, answer, resolution, rating and reopening, between the team page and the portal."""
        from test_business_routes import BusinessServer
        api = BusinessServer(self)
        chain = api.chain('support')
        client = api.session('CLIENT', 'client-support', organization=chain['organization'])
        api.session('COMMERCIAL', 'commercial-support')
        api.ok('POST', '/api/admin/client-portal', {'title': 'Panne fictive', 'description': 'Accès impossible'}, client, 201)
        context = self.context.browser.new_context(base_url=api.origin)
        self.addCleanup(context.close)
        context.add_cookies([{'name': 'dsig_session', 'value': client, 'url': api.origin}])
        portal = context.new_page()
        portal.on('console', lambda m: self.errors.append(m.text) if m.type == 'error' else None)
        portal.on('pageerror', lambda e: self.errors.append(str(e)))

        def thread():
            portal.goto('/client-portal.html')
            portal.locator('#kind').select_option('tickets')
            button = portal.get_by_role('button', name='Ouvrir la conversation : Panne fictive')
            button.focus()
            portal.keyboard.press('Enter')
            expect(portal.locator('.thread')).to_be_visible()
            return portal.locator('#rows article').filter(has_text='Panne fictive')

        def narrow(page, name):
            for width in (360, 1440):
                page.set_viewport_size({'width': width, 'height': 900})
                self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth+1'), (name, width))
                if os.environ.get('DSIG_SHOTS'):
                    page.screenshot(path=f"{os.environ['DSIG_SHOTS']}/{name}-{width}.png", full_page=True)

        self.page.goto(api.origin + '/alerts.html')
        self.page.locator('#token').fill(api.admin_token)
        self.page.locator('#login-form button').click()
        self.page.locator('#kind').select_option('TICKET')
        self.page.locator('#filter button').first.click()
        expect(self.page.locator('#rows tr')).to_have_count(1)
        expect(self.page.locator('#rows a')).to_have_attribute('href', 'support.html')
        self.page.goto(api.origin + '/support.html')
        self.page.locator('#token').fill(api.admin_token)
        self.page.locator('#login-form button').click()
        ticket = self.page.locator('#rows article').filter(has_text='Panne fictive')
        # Keyboard only: open the ticket, the focus goes to its content.
        ticket.get_by_role('button', name='Ouvrir le ticket Panne fictive').focus()
        self.page.keyboard.press('Enter')
        expect(ticket.get_by_role('button', name='Fermer le ticket Panne fictive')).to_have_attribute('aria-expanded', 'true')
        expect(ticket.locator('div[tabindex]')).to_be_focused()
        ticket.get_by_label('Nouvelle note interne').fill('NOTE-INTERNE fictive')
        ticket.get_by_role('button', name='Ajouter la note').click()
        expect(ticket.locator('.thread .note')).to_contain_text('NOTE-INTERNE fictive')
        ticket.locator('[name=assignee_id]').select_option(label='commercial-support')
        ticket.locator('[name=priority]').select_option('CRITIQUE')
        ticket.get_by_role('button', name='Enregistrer le suivi').click()
        expect(ticket).to_contain_text('priorité critique · Autre · commercial-support')
        ticket.get_by_label('Réponse visible par le client').fill('Quel navigateur ?')
        ticket.get_by_label('Attendre une réponse du client').check()
        ticket.get_by_role('button', name='Envoyer la réponse').click()
        expect(ticket).to_contain_text('Attente client')
        narrow(self.page, 'support-equipe')
        own = thread()
        expect(own).to_contain_text('En attente de votre réponse')
        expect(own).to_contain_text('Quel navigateur ?')
        # A message from the client makes the version seen by the team obsolete; the typed text is kept.
        own.get_by_label('Votre message').fill('Firefox fictif')
        own.get_by_role('button', name='Envoyer le message').click()
        expect(own.locator('.thread')).to_contain_text('Firefox fictif')
        ticket.get_by_label('Résolution du ticket (note interne)').fill('NOTE-INTERNE de résolution')
        ticket.get_by_role('button', name='Résoudre le ticket client').click()
        expect(self.page.locator('#notice')).to_contain_text('version obsolète')
        expect(ticket.locator('.thread').first).to_contain_text('Firefox fictif')
        expect(ticket.get_by_label('Résolution du ticket (note interne)')).to_have_value('NOTE-INTERNE de résolution')
        ticket.get_by_label('Dernier message visible par le client').fill('Accès rétabli')
        ticket.get_by_role('button', name='Résoudre le ticket client').click()
        expect(self.page.locator('#rows')).not_to_contain_text('Panne fictive')
        own = thread()
        expect(own).to_contain_text('Accès rétabli')
        narrow(portal, 'support-portail')
        own.get_by_label('Êtes-vous satisfait de la réponse ?').select_option('2')
        own.get_by_role('button', name='Donner mon avis').click()
        expect(own).to_contain_text('Votre avis : 2 sur 5')
        expect(own.get_by_role('button', name='Donner mon avis')).to_have_count(0)
        own.get_by_label('Pourquoi rouvrir cette demande ?').fill('Panne revenue')
        own.get_by_role('button', name='Rouvrir la demande').click()
        expect(own.locator('.thread')).to_contain_text('Panne revenue')
        self.assertNotIn('NOTE-INTERNE', portal.content())
        self.page.locator('#status').select_option('OUVERT')
        expect(ticket).to_contain_text('Ouvert · priorité critique')
        expect(self.page.locator('#account-rows')).to_contain_text('CSAT 0 % (n=1)')
        self.assertEqual([e for e in self.errors if '409' not in e], [])

    def test_duplicate_opportunity_and_followup_reminder(self):
        from datetime import date, timedelta
        import notifications
        from test_business_routes import BusinessServer
        api = BusinessServer(self)
        self.page.goto(api.origin + '/crm.html')
        self.page.locator('#token').fill(api.admin_token)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        editor = self.page.locator('#editor')
        for expected in ('Démo V293', 'Une opportunité ouverte porte déjà ce titre'):
            editor.locator('[name=company]').fill('Prospect V293 fictif')
            editor.locator('[name=title]').fill('Démo V293')
            self.page.locator('#save').click()
            expect(self.page.locator('#rows' if expected == 'Démo V293' else '#notice')).to_contain_text(expected)
        expect(editor.locator('[name=title]')).to_have_value('Démo V293')
        with api.db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM opportunities").fetchone()[0], 1)
            notifications.run(db, date.today() + timedelta(days=9))
        self.page.goto(api.origin + '/notifications.html')
        self.page.locator('#token').fill(api.admin_token)
        self.page.locator('#login-form button').click()
        row = self.page.locator('#rows tr').filter(has_text='Démo V293')
        expect(row).to_contain_text('Opportunité sans suite prévue')
        expect(row).to_contain_text('sans relance, tâche ni rendez-vous prévus')
        self.assertEqual([e for e in self.errors if '409' not in e], [])

    def test_crm_qualification_editor(self):
        self.page.goto('/crm.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        editor = self.page.locator('#editor')
        editor.locator('[name=company]').fill('Prospect V125 fictif')
        editor.locator('[name=title]').fill('Démo V125')
        editor.locator('[name=qualification_need]').select_option('YES')
        editor.locator('[name=qualification_budget]').select_option('YES')
        editor.locator('[name=qualification_demo_status]').select_option('SCHEDULED')
        editor.locator('[name=qualification_demo_date]').fill('2027-01-15')
        expect(editor.locator('.crm-qualification p')).to_contain_text('2/4')
        self.page.locator('#save').click()
        expect(self.page.locator('#rows')).to_contain_text('Démo V125')
        self.page.locator('#rows').get_by_role('button', name='Modifier').click()
        expect(editor.locator('[name=qualification_need]')).to_have_value('YES')
        expect(editor.locator('[name=qualification_demo_date]')).to_have_value('2027-01-15')
        self.page.set_viewport_size({'width':390,'height':844})
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        self.assertEqual(self.errors, [])

    def test_admin_mfa_all_modules_and_logout(self):
        self.activate('admin.e2e', 'ADMIN')
        expect(self.page.locator('#modules a')).to_have_count(0)
        expect(self.page.locator('#notice')).to_contain_text('MFA obligatoire')
        self.page.locator('#mfa-setup [name=password]').fill(self.password)
        self.page.locator('#mfa-setup button').click()
        expect(self.page.locator('#mfa-pending')).to_be_visible()
        secret = self.page.locator('#secret').input_value()
        self.page.locator('#mfa-confirm [name=code]').fill(server.authentication.totp(secret, int(time.time())//30))
        self.page.locator('#mfa-confirm button').click()
        expect(self.page.locator('#recovery')).to_be_visible()
        code = self.page.locator('#recovery-codes').inner_text().splitlines()[0]
        self.page.locator('#dismiss-recovery').click()
        self.login('admin.e2e', code)
        expect(self.page.locator('#modules a')).to_have_count(17)
        for module in ('admin','crm','taches','appointments','support','quotes','tenders','consultants','recruitment','missions','billing','direction','accounts','audit','documents','alerts','notifications'):
            with self.subTest(module=module):
                self.page.goto('/'+module+'.html')
                if module=='audit':
                    expect(self.page.locator('#notice')).to_contain_text('événements correspondants')
                    expect(self.page.locator('#rows tr').first).to_be_visible()
                    expect(self.page.get_by_role('combobox',name='Éléments par page')).to_have_value('10')
                else: expect(self.page.locator('#dashboard' if module=='admin' else '#workspace')).to_be_visible()
                active = self.page.locator('.app-sidebar nav a[aria-current="page"]')
                expect(active).to_have_attribute('href', module+'.html')
                expect(active).to_have_css('min-height','44px')
                expect(active).to_have_css('font-weight','700')
                expect(self.page.locator('body')).to_have_css('background-color','rgb(245, 246, 250)')
                self.assert_responsive(module)
                if module=='accounts':
                    expect(self.page.locator('#events')).to_have_count(0)
                    expect(self.page.locator('.app-sidebar nav a[href="audit.html"]')).to_be_visible()
                    own=self.page.locator('#rows tr').filter(has_text='admin.e2e')
                    expect(own).to_contain_text('Activé')
                    expect(own.get_by_role('combobox')).to_be_disabled()
                    expect(own.get_by_role('button')).to_be_disabled()
                    self.page.locator('#create [name=username]').fill('commercial.v53')
                    self.page.locator('#create [name=role]').select_option('COMMERCIAL')
                    self.page.locator('#create button[type=submit]').click()
                    expect(self.page.locator('#key')).to_be_visible()
                    expect(self.page.locator('#rows tr').filter(has_text='commercial.v53')).to_contain_text('À activer')
                    self.page.locator('#clear-key').click()
                    expect(self.page.locator('#key')).to_be_hidden()
                if module in ('crm','missions','billing'):
                    links=self.page.locator('.workflow-nav a')
                    self.assertGreaterEqual(links.count(),2)
                    for link in links.all():
                        target=link.get_attribute('href')
                        expect(self.page.locator(target)).to_be_visible()
                    links.last.click()
                    self.assertTrue(self.page.evaluate('location.hash.length > 1'))
                    self.page.set_viewport_size({'width':390,'height':844})
                    self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
                    self.page.set_viewport_size({'width':1280,'height':900})
                if module=='crm':
                    expect(self.page.locator('#catalogue-rows')).to_contain_text('Guinée Logistique')
                    expect(self.page.locator('#catalogue-rows')).to_contain_text('Prototype de démonstration')
                    sc=self.page.locator('#sc-form')
                    sc.locator('[name=period]').fill('2026-11')
                    for key,value in {'shipments':100,'on_time':95,'otif':90,'checked':50,'accurate':48,'cost':100000,'km':1000}.items():
                        sc.locator('[name='+key+']').fill(str(value))
                    sc.get_by_role('button',name='Calculer les indicateurs').click()
                    expect(self.page.locator('#sc-results .count')).to_have_count(5)
                    expect(self.page.locator('#sc-results')).to_contain_text('90 %')
                    expect(self.page.locator('#sc-results')).to_contain_text('96 %')
                    sc.locator('[name=otif]').fill('96')
                    sc.get_by_role('button',name='Calculer les indicateurs').click()
                    expect(self.page.locator('#sc-notice')).to_contain_text('Incohérence')
                    expect(self.page.locator('#sc-results .count')).to_have_count(0)
                    for key in ('shipments','on_time','otif','checked','accurate','km'):
                        sc.locator('[name='+key+']').fill('0')
                    sc.get_by_role('button',name='Calculer les indicateurs').click()
                    expect(self.page.locator('#sc-results .count').filter(has_text='Non calculable')).to_have_count(5)
                    sc.get_by_role('button',name='Effacer le diagnostic').click()
                    expect(self.page.locator('#sc-results .count')).to_have_count(0)
                    self.page.locator('#org-editor [name=name]').fill('Organisation fictive E2E')
                    self.page.locator('#org-editor [name=kind]').select_option('CLIENT')
                    self.page.locator('#org-editor button').first.click()
                    expect(self.page.locator('#org-rows')).to_contain_text('Organisation fictive E2E')
                    self.page.locator('#org-rows').get_by_role('button',name='Associer').click()
                    self.page.locator('#editor [name=title]').fill('Mission fictive E2E')
                    self.page.locator('#save').click()
                    expect(self.page.locator('#rows')).to_contain_text('Mission fictive E2E')
                    self.page.locator('#rows').get_by_role('button',name='Modifier').click()
                    expect(self.page.locator('#editor [name=organization_id]')).not_to_have_value('')
                if module=='direction':
                    expect(self.page.locator('.app-sidebar nav a[aria-current="page"]')).to_have_text('Pilotage')
                    expect(self.page.locator('#breakdown .status-card')).to_have_count(5)
                    self.page.set_viewport_size({'width':390,'height':844})
                    self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
                    self.page.set_viewport_size({'width':1280,'height':900})
                    expect(self.page.locator('#control-tables table')).to_have_count(6)
                    expect(self.page.locator('#control-tables')).to_contain_text('Budget coût consommé (%)')
                    expect(self.page.locator('#control-tables')).to_contain_text('Rentabilité par contrat')
                    expect(self.page.locator('#control-tables')).to_contain_text('Flux net affecté')
                    expect(self.page.locator('#control-tables')).to_contain_text('Jours facturables / travaillés (%)')
                    self.page.locator('#control-currency').select_option('GNF')
                    expect(self.page.locator('#control-tables')).to_contain_text('Aucun résultat.')
                    expect(self.page.locator('#control-tables')).to_contain_text('Flux de trésorerie enregistrés')
                    self.page.locator('#control-export-table').select_option('3')
                    with self.page.expect_download() as download:
                        self.page.locator('#control-export').click()
                    self.assertEqual(download.value.suggested_filename,'dsig-pilotage-tresorerie.csv')
                    csv=Path(download.value.path()).read_text(encoding='utf-8-sig')
                    self.assertIn('"Devise";"Entrées";"Sorties";"Flux net"',csv)
                    self.assertEqual(self.page.evaluate("controlCsvCell('=1+1')"), "\"'=1+1\"")
                    self.assertEqual(self.page.evaluate("controlCsvCell('-1000')"), '"-1000"')
                    self.page.locator('#report-start').fill('2020-01-01')
                    self.page.locator('#report-end').fill('2020-01-31')
                    self.page.locator('#report-form').get_by_role('button',name='Afficher').click()
                    expect(self.page.locator('#report-rows')).to_contain_text('-1000')
                    expect(self.page.locator('#report-export')).to_be_enabled()
                if module=='alerts':
                    expect(self.page.locator('#alert-counts .count')).to_have_count(10)
                    self.page.locator('#horizon').select_option('60')
                    self.page.locator('#filter button').click()
                    expect(self.page.locator('#summary')).to_contain_text('60 jours')
                if module=='billing':
                    self.page.locator('#expense [name=reference]').fill('DEP-E2E')
                    self.page.locator('#expense [name=amount]').fill('1000')
                    self.page.locator('#expense [name=paid_date]').fill('2020-01-01')
                    self.page.locator('#expense [name=description]').fill('Décaissement fictif')
                    self.page.locator('#expense button').click()
                    expect(self.page.locator('#expense-rows')).to_contain_text('DEP-E2E')
                    expect(self.page.locator('#cash-rows')).to_contain_text('-1000')
        self.page.goto('/connexion.html')
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#logout').click()
        expect(self.page.locator('#login')).to_be_visible()
        self.page.goto('/admin.html')
        expect(self.page.locator('#login')).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_consultant_scope(self):
        profile = self.seed('/api/admin/consultants', {'name':'Consultant fictif','email':'qa@example.invalid','role':'Data Engineer','skills':'Python','location':'Guinée','experience':'5','availability':'Immédiate','notes':'','status':'DISPONIBLE'})
        self.activate('consultant.e2e', 'CONSULTANT', profile['id'])
        expect(self.page.locator('#modules a')).to_have_count(1)
        self.page.locator('#modules a').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        expect(self.page.locator('.app-sidebar nav a')).to_have_count(2)
        expect(self.page.locator('.app-sidebar nav a[href="my-activity.html"]')).to_be_visible()
        expect(self.page.locator('.app-sidebar nav a[href="accounts.html"]')).to_have_count(0)
        self.assert_responsive('my-activity.html')
        self.page.goto('/accounts.html')
        expect(self.page.locator('#notice')).to_contain_text('Permission insuffisante')
        expect(self.page.locator('#workspace')).to_be_hidden()
        self.assertEqual(self.errors, [])


    def test_non_admin_role_navigation_and_api_matrix(self):
        profile = self.seed('/api/admin/consultants', {'name':'Consultant V90 fictif','email':'v90@example.invalid','role':'Data Engineer','skills':'Python','location':'Guinée','experience':'5','availability':'Immédiate','notes':'','status':'DISPONIBLE'})
        opportunity = self.seed('/api/admin/crm', {'company':'Client V90 fictif','contact':'Contact fictif','email':'client90@example.invalid','title':'Forfait V90','mode':'FORFAIT','skills':'Python','consultant_id':'','next_action':'','followup':'','notes':'','status':'QUALIFIE'})
        quote = self.seed('/api/admin/quotes', {'opportunity_id':opportunity['id'],'title':'Livraison V90','scope':'Livrable fictif','mode':'FORFAIT','currency':'EUR','days':'5','rate':'0','daily_cost':'100','expenses':'0','fixed_price':'1000','status':'PROPOSE','valid_until':'2099-01-01','terms':'Recette fictive'})
        route = '/api/admin/quotes/'+quote['id']
        for action in ('TRANSMIS','ACCEPTE'):
            response = self.context.request.post(route+'/transmission',data={'version':1,'action':action,'evidence':'Preuve fictive V90'},headers={'Authorization':'Bearer '+server.ADMIN_TOKEN})
            self.assertEqual(response.status,200,response.text())
        self.seed(route+'/contract',{'version':2,'reference':'V90-CONTRAT','signed_date':'2020-01-01','evidence':'Signature fictive'})
        self.seed('/api/admin/missions',{'quote_id':quote['id'],'consultant_id':profile['id'],'contract_ref':'V90-CONTRAT','start_date':'2020-01-01','end_date':'2020-01-31'})
        # Independent business expectations, not derived from the implementation.
        matrix = {
            'DIRECTION': ({'direction','billing','missions','quotes','crm','tenders','alerts'}, {'notifications'}),
            'COMMERCIAL': ({'consultants'}, {'requests','crm','quotes','tenders','notifications'}),
            'RH': ({'requests'}, {'consultants','recruitment'}),
            'PROJET': ({'consultants','quotes'}, {'missions','notifications'}),
            'CONTROLE': ({'direction','missions','billing','quotes'}, set()),
            'COMPTABLE': ({'missions'}, {'billing','notifications'}),
            'AUDITEUR': ({'direction','audit'}, set()),
        }
        pages = {
            'requests':'admin.html', 'crm':'crm.html', 'quotes':'quotes.html',
            'tenders':'tenders.html', 'consultants':'consultants.html',
            'recruitment':'recruitment.html', 'missions':'missions.html',
            'billing':'billing.html', 'direction':'direction.html',
            'accounts':'accounts.html', 'audit':'audit.html',
            'documents':'documents.html', 'alerts':'alerts.html',
            'notifications':'notifications.html',
        }
        nested = {
            'crm': ('crm/tasks','crm/catalogue','crm/organizations','crm/appointments','crm/saas-commercial','crm/saas-renewals','crm/customer-success','crm/customer-growth','crm/partners'),
            'billing': ('billing/expenses','billing/milestones','billing/contracts','billing/schedule','billing/receivables','billing/forecast','billing/planned-expenses','billing/saas-monthly','billing/partner-commissions','billing/partner-targets','billing/partner-costs','billing/reconciliation'),
            'direction': ('direction/saas-monthly','direction/saas-commercial','direction/saas-renewals','direction/customer-success','direction/customer-growth','direction/partners','direction/partner-commissions','direction/partner-profitability','direction/partner-targets','direction/financial-consolidation','direction/reconciliation'),
            'missions': ('missions/eligible',),
        }
        for role, (read, write) in matrix.items():
            with self.subTest(role=role):
                self.context.clear_cookies()
                # Isolate each fictitious user's login rate-limit fixture.
                server.authentication.ATTEMPTS.clear()
                username = role.lower()+'.v56'
                self.activate(username, role)
                if role in {'DIRECTION','CONTROLE','COMPTABLE','AUDITEUR'}:
                    expect(self.page.locator('#modules a')).to_have_count(0)
                    self.page.locator('#mfa-setup [name=password]').fill(self.password)
                    self.page.locator('#mfa-setup button').click()
                    expect(self.page.locator('#mfa-pending')).to_be_visible()
                    secret = self.page.locator('#secret').input_value()
                    self.page.locator('#mfa-confirm [name=code]').fill(server.authentication.totp(secret, int(time.time())//30))
                    self.page.locator('#mfa-confirm button').click()
                    expect(self.page.locator('#recovery')).to_be_visible()
                    code = self.page.locator('#recovery-codes').inner_text().splitlines()[0]
                    self.page.locator('#dismiss-recovery').click()
                    self.login(username, code)
                allowed = read | write
                expected = {pages[resource] for resource in allowed}
                if 'crm' in allowed:
                    expected.update({'appointments.html','taches.html','support.html'})
                expect(self.page.locator('#modules a')).to_have_count(len(expected))
                self.assertEqual(set(self.page.locator('#modules a').evaluate_all('(nodes) => nodes.map(a => a.getAttribute("href"))')), expected)
                for resource in allowed:
                    mode = 'Lecture / écriture' if resource in write else 'Lecture'
                    expect(self.page.locator(f'#modules a[href="{pages[resource]}"] .module-mode')).to_have_text(mode)
                # Direct API checks use the authenticated browser cookie, never bootstrap.
                headers = {'Authorization':'Bearer session'}
                for resource in pages:
                    response = self.context.request.get('/api/admin/'+resource, headers=headers)
                    self.assertEqual(response.status, 200 if resource in allowed else 403, f'{role}: {resource}')
                for resource, paths in nested.items():
                    for path in paths:
                        response = self.context.request.get('/api/admin/'+path, headers=headers)
                        self.assertEqual(response.status, 200 if resource in allowed else 403, f'{role}: {path}')
                for target in sorted(expected):
                    with self.subTest(role=role, target=target):
                        response = self.page.goto('/'+target)
                        self.assertEqual(response.status, 200)
                        nav = self.page.locator('.app-sidebar nav a')
                        expect(nav).to_have_count(len(expected)+1)
                        self.assertEqual(set(nav.evaluate_all('(nodes) => nodes.map(a => a.getAttribute("href"))')), expected | {'connexion.html'})
                        expect(self.page.locator('.app-sidebar nav a[aria-current="page"]')).to_have_attribute('href', target)
                        if target == 'audit.html':
                            expect(self.page.locator('#notice')).to_contain_text('événements correspondants')
                        else:
                            expect(self.page.locator('#dashboard' if target=='admin.html' else '#workspace')).to_be_visible()
                        if target == 'missions.html':
                            response = self.context.request.get('/api/admin/missions', headers=headers)
                            self.assertEqual(response.json()['can_write'], 'missions' in write)
                            if 'missions' in write:
                                expect(self.page.locator('#mission')).to_be_visible()
                            else:
                                expect(self.page.locator('#mission')).to_be_hidden()
                                row = self.page.locator('#rows tr').filter(has_text='Livraison V90')
                                expect(row).to_be_visible()
                                row.locator('.row-actions summary').click()
                                expect(row.get_by_role('button',name='Clôturer')).to_have_count(0)
                                row.get_by_role('button',name='CRA',exact=True).click()
                                expect(self.page.locator('#cra')).to_be_visible()
                                expect(self.page.locator('#activity')).to_be_hidden()
                                self.assertEqual(self.context.request.post('/api/admin/missions', headers={**headers,'Origin':self.url}, data={}).status,403)
                        self.assert_responsive(target)
                self.page.goto('/accounts.html')
                expect(self.page.locator('#notice')).to_contain_text('Permission insuffisante')
                expect(self.page.locator('#workspace')).to_be_hidden()
                self.page.goto('/connexion.html')
                expect(self.page.locator('#workspace')).to_be_visible()
                self.page.locator('#logout').click()
                expect(self.page.locator('#login')).to_be_visible()
                revoked = self.context.request.get('/api/admin/'+sorted(allowed)[0], headers=headers)
                self.assertEqual(revoked.status, 401, f'{role}: session after logout')
        self.assertEqual(self.errors, [])

    def test_client_portal_session_and_support(self):
        org=self.seed('/api/admin/crm/organizations',{'name':'Client navigateur fictif','kind':'CLIENT','country':'Guinée','notes':''})
        account=self.seed('/api/admin/accounts',{'username':'client.browser','role':'CLIENT','consultant_id':'','organization_id':org['id']})
        self.page.goto('/connexion.html')
        for name,value in {'username':'client.browser','key':account['key'],'password':self.password}.items():
            self.page.locator(f'#activate [name={name}]').fill(value)
        self.page.locator('#activate button').click()
        expect(self.page.locator('#notice')).to_contain_text('Activation effectuée')
        self.login('client.browser')
        expect(self.page.locator('#modules a')).to_have_count(0)
        self.page.locator('#mfa-setup [name=password]').fill(self.password)
        self.page.locator('#mfa-setup button').click()
        expect(self.page.locator('#mfa-pending')).to_be_visible()
        secret=self.page.locator('#secret').input_value()
        self.page.locator('#mfa-confirm [name=code]').fill(server.authentication.totp(secret,int(time.time())//30))
        self.page.locator('#mfa-confirm button').click()
        expect(self.page.locator('#recovery')).to_be_visible()
        code=self.page.locator('#recovery-codes').inner_text().splitlines()[0]
        self.page.locator('#dismiss-recovery').click()
        self.login('client.browser',code)
        expect(self.page.locator('#modules a')).to_have_count(1)
        self.page.locator('#modules a[href="client-portal.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        expect(self.page.locator('#organization')).to_have_text('Client navigateur fictif')
        self.page.locator('#kind').select_option('access')
        expect(self.page.locator('#rows')).to_contain_text('client.browser')
        expect(self.page.locator('#rows')).to_contain_text('Accès actif')
        self.page.get_by_role('button',name='Demander un changement d’accès').click()
        expect(self.page.locator('#ticket [name=category]')).to_have_value('ACCES')
        expect(self.page.locator('#ticket [name=title]')).to_be_focused()
        self.page.locator('#ticket [name=title]').fill('Demande fictive navigateur')
        self.page.locator('#ticket [name=description]').fill('Description de test')
        self.page.locator('#ticket button').click()
        expect(self.page.locator('#rows')).to_contain_text('Demande fictive navigateur')
        self.assert_responsive('client-portal.html')
        # Documents: invisible until an administrator publishes one exact version.
        import base64
        pdf=b'%PDF-1.4\nportal fictive\n%%EOF'
        opportunity=self.seed('/api/admin/crm',{'company':'Client navigateur fictif','contact':'','email':'portail@example.invalid','title':'Dossier portail','mode':'REGIE','skills':'','consultant_id':'','next_action':'','followup':'','notes':'','status':'QUALIFIE','organization_id':org['id']})
        quote=self.seed('/api/admin/quotes',{'opportunity_id':opportunity['id'],'title':'Devis portail','scope':'S','mode':'REGIE','currency':'EUR','days':'1','rate':'500','daily_cost':'300','expenses':'0','fixed_price':'0','status':'PROPOSE','valid_until':'2099-12-31','terms':'T'})
        with patch.dict(os.environ,{'DSIG_DOCUMENT_KEY':Fernet.generate_key().decode()}),patch('antivirus.scan'):
            document=self.seed('/api/admin/documents',{'category':'DEVIS','entity_id':quote['id'],'title':'Devis signé fictif','content':base64.b64encode(pdf).decode()})
            self.page.locator('#kind').select_option('documents')
            expect(self.page.locator('#rows')).to_contain_text('Aucun document publié')
            staff=self.context.browser.new_context(base_url=self.url)
            try:
                page=staff.new_page();page.goto('/documents.html')
                page.locator('#token').fill(server.ADMIN_TOKEN);page.locator('#login-form button').click()
                row=page.locator('#rows tr').filter(has_text='Devis signé fictif')
                row.locator('.row-actions summary').click()
                row.get_by_role('button',name='Publication client').click()
                page.get_by_role('button',name='Publier cette version pour Client navigateur fictif').click()
                expect(page.locator('#publication-body')).to_contain_text('Visible par Client navigateur fictif')
                self.page.locator('#kind').select_option('contracts')
                self.page.locator('#kind').select_option('documents')
                expect(self.page.locator('#rows')).to_contain_text('Devis signé fictif')
                with self.page.expect_download() as download:
                    self.page.get_by_role('button',name='Télécharger Devis signé fictif').click()
                self.assertEqual(Path(download.value.path()).read_bytes(),pdf)
                self.assert_responsive('client-portal.html')
                page.get_by_role('button',name='Retirer l’accès de Client navigateur fictif').click()
                expect(page.locator('#publication-body')).to_contain_text('Non visible')
            finally:staff.close()
            self.assertEqual(self.context.request.get('/api/admin/client-portal/documents/'+document['id'],headers={'Authorization':'Bearer session'}).status,404)
        self.page.locator('#logout').click()
        self.page.wait_for_url('**/connexion.html')
        expect(self.page.locator('#login')).to_be_visible()
        self.assertEqual(self.context.request.get('/api/admin/client-portal',headers={'Authorization':'Bearer session'}).status,401)
        self.assertEqual(self.errors,[])

    def test_credit_note_journey(self):
        from test_business_routes import BusinessServer
        api = BusinessServer(self)
        api.chain('avoir')
        self.page.goto(api.origin + '/billing.html')
        self.page.locator('#token').fill(api.admin_token)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#rows')).to_contain_text('I-avoir')

        def credit(reference, amount):
            self.page.locator('#credit-invoice').select_option(index=1)
            for name, value in {'reference': reference, 'amount': amount, 'issued_date': '2020-03-01', 'reason': 'Remise fictive'}.items():
                self.page.locator(f'#credit [name={name}]').fill(value)
            self.page.locator('#credit button').click()

        credit('AV-TROP', '401')
        expect(self.page.locator('#notice')).to_contain_text('Avoir supérieur au solde restant dû')
        expect(self.page.locator('#rows')).not_to_contain_text('avoirs')
        credit('AV-PARTIEL', '150')
        expect(self.page.locator('#rows')).to_contain_text('avoirs 150')
        expect(self.page.locator('#totals tr').first.locator('td')).to_have_text(['EUR', '400', '150', '0', '250', '250'])
        self.shots('credit', '#avoirs')
        credit('AV-SOLDE', '250')
        expect(self.page.locator('#rows')).to_contain_text('Soldée')
        expect(self.page.locator('#credit-invoice option')).to_have_count(1)
        self.assertEqual(self.errors, [])

    def test_payment_correction_and_suspended_subscription(self):
        import test_treasury_corrections as finance
        case = finance.Finance()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.pay('100')
        case.subscribe(['18'])
        api = case.s
        self.page.on('dialog', lambda dialog: dialog.accept())

        def open_as(session):
            self.context.clear_cookies()
            self.context.add_cookies([{'name': 'dsig_session', 'value': session, 'url': api.origin}])
            self.page.goto(api.origin + '/billing.html')
            entry = self.page.locator('#corrections-encaissements article').filter(has_text='P-1 —')
            expect(entry).to_contain_text('Saisi : 100 EUR')
            entry.locator('summary').click()
            return entry

        entry = open_as(case.clerk)
        expect(self.page.locator('#cash-rows tr').first.locator('td')).to_have_text(['EUR', '118.00', '0', '118.00', '100', '18.00', '0'])
        entry.get_by_label('Montant réellement encaissé (EUR)').fill('501')
        entry.get_by_label('Motif de la correction').fill('Erreur de saisie fictive')
        entry.get_by_label('Référence du justificatif').fill('Relevé fictif')
        entry.get_by_role('button', name='Demander la correction').click()
        expect(self.page.locator('#corrections-encaissements')).to_contain_text('supérieur au solde')
        entry.get_by_label('Montant réellement encaissé (EUR)').fill('10')
        entry.get_by_role('button', name='Demander la correction').click()
        expect(self.page.locator('#corrections-encaissements')).to_contain_text('1 correction(s) en attente')
        expect(self.page.locator('#rows tr').first.locator('td').nth(2)).to_have_text('100')
        entry = open_as(case.boss)
        self.shots('correction', '#corrections-encaissements')
        entry.get_by_label('Motif de la décision').fill('Contrôle fictif')
        entry.get_by_role('button', name='Enregistrer la décision').click()
        expect(entry).to_contain_text('Après correction : 10.00 EUR')
        expect(self.page.locator('#rows tr').first.locator('td').nth(3)).to_have_text('390.00')
        case_sub = f'/api/admin/crm/saas-subscriptions/{case.sub}/decision'
        api.ok('POST', case_sub, {'version': 0, 'action': 'SUSPENSION', 'effective_on': finance.TODAY, 'evidence': 'Fictif'})
        self.page.goto(api.origin + '/crm.html')
        expect(self.page.locator('#saas-subscription-metrics')).to_contain_text('MRR suspendu 100.00 EUR')
        box = self.page.locator('#saas-subscription-rows > details').first
        expect(box).to_contain_text('SUSPENDU')
        box.locator('summary').first.click()
        box.get_by_role('button', name='Voir l’échéancier de facturation').click()
        expect(box).to_contain_text('Suspendu : aucune facturation')
        self.assertEqual(self.errors, [])

    def shots(self, name, target):
        """No page overflow at phone and desktop widths; screenshots only when DSIG_SHOTS names a directory."""
        for width in (360, 1440):
            self.page.set_viewport_size({'width': width, 'height': 900})
            self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth>innerWidth+1'), (name, width))
            if os.environ.get('DSIG_SHOTS'):
                self.page.locator(target).screenshot(path=f"{os.environ['DSIG_SHOTS']}/{name}-{width}.png")

    def test_stored_markup_stays_text_on_every_private_page(self):
        """Markup stored in every free-text column is shown as text: no element, no script, no blocked attempt."""
        from test_business_routes import BusinessServer
        api = BusinessServer(self)
        chain = api.chain('xss')
        day = '2020-02-01'
        api.ok('POST', '/api/admin/billing/expenses', dict(reference='D', currency='EUR', amount='5', paid_date=day, category='AUTRE', description='D', mission_id=chain['mission']), status=201)
        api.ok('POST', '/api/admin/billing/payments', dict(invoice_id=chain['invoice'], reference='P', amount='10', paid_date=day), status=201)
        client = api.session('CLIENT', 'client.xss', organization=chain['organization'])
        ticket = api.ok('POST', '/api/admin/client-portal', dict(title='T', description='D'), client, 201)['id']
        api.ok('POST', f'/api/admin/client-portal/tickets/{ticket}/messages', dict(body='M'), client, 201)
        people = {'admin': api.session('ADMIN', 'admin.xss'), 'client': client, 'consultant': api.session('CONSULTANT', 'consultant.xss', consultant=chain['consultant'])}
        free = {'name', 'company', 'contact', 'title', 'skills', 'next_action', 'notes', 'role', 'location', 'experience', 'availability', 'scope', 'terms', 'evidence', 'description',
                'reference', 'contract_ref', 'nom', 'org', 'solution', 'message', 'telephone', 'client', 'owner', 'body', 'request_text', 'reply', 'details', 'label', 'reason', 'comment'}
        mark = '"><img data-xss src=x onerror="window.xss=1"><script data-xss>window.xss=1</script><a data-xss href="javascript:window.xss=1">'
        poisoned = set()
        with api.db() as db, db:
            db.execute("INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES('11111111-1111-4111-8111-111111111111','N','O','n@example.invalid','Autre demande','S','M')")
            db.execute("INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES('22222222-2222-4222-8222-222222222222','N','O','n@example.invalid','Candidature spontanée','S','M')")
            db.execute("INSERT INTO tenders(id,title,client,reference,deadline,owner,notes,currency,budget) VALUES('33333333-3333-4333-8333-333333333333','T','C','R','2099-01-01','O','N','EUR','')")
            db.commit()
            server.notifications.run(db, date.today())
            for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
                if table in ('accounts', 'credentials', 'mfa', 'sessions'):
                    continue
                for column in free & {c[1] for c in db.execute(f'PRAGMA table_info("{table}")')}:
                    # rowid keeps unique columns unique.
                    if db.execute(f'UPDATE "{table}" SET "{column}"=? || rowid', (mark,)).rowcount:
                        poisoned.add((table, column))
        self.assertGreaterEqual(len(poisoned), 40, sorted(poisoned))
        self.context.add_init_script("window.blocked=[];addEventListener('securitypolicyviolation',e=>blocked.push(e.violatedDirective+' '+e.blockedURI))")
        pages = {'client': ['client-portal'], 'consultant': ['my-activity'], 'admin': sorted(
            x.stem for x in Path('dist').glob('*.html') if 'id="workspace"' in x.read_text(encoding='utf-8') or x.stem in ('admin', 'audit', 'rapport', 'modeles-email'))}
        pages['admin'] = [x for x in pages['admin'] if x not in ('client-portal', 'my-activity', 'connexion')] + ['client']
        shown = set()
        for person, names in pages.items():
            self.context.clear_cookies()
            self.context.add_cookies([{'name': 'dsig_session', 'value': people[person], 'url': api.origin}])
            for name in names:
                with self.subTest(page=name):
                    self.page.goto(f'{api.origin}/{name}.html' + (f"?id={chain['organization']}" if name == 'client' else ''))
                    self.page.wait_for_load_state('networkidle')
                    self.page.evaluate("document.querySelectorAll('details').forEach(d=>{d.open=true})")
                    self.page.wait_for_load_state('networkidle')
                    self.assertEqual(self.page.evaluate("[document.querySelectorAll('[data-xss]').length,window.xss??null,blocked]"), [0, None, []])
                    if self.page.evaluate("document.documentElement.textContent.includes('data-xss') || [...document.querySelectorAll('input,textarea')].some(e=>e.value.includes('data-xss'))"):
                        shown.add(name)
        self.assertEqual(self.errors, [])
        # The check means something only where stored text is really displayed.
        self.assertLessEqual({'admin', 'alerts', 'billing', 'client', 'client-portal', 'consultants', 'crm', 'documents', 'missions', 'my-activity', 'notifications',
                              'quotes', 'recruitment', 'support', 'tenders'}, shown)
        # Control: the same text inserted as HTML is detected.
        self.assertGreater(self.page.evaluate("t=>{document.body.insertAdjacentHTML('beforeend',t);return document.querySelectorAll('[data-xss]').length}", mark), 0)

    def test_anonymous_private_routes_and_crm_workspace(self):
        # A public static shell must not grant access to private records.
        paths = (
            'requests','crm','crm/catalogue','crm/organizations','crm/appointments',
            'quotes','tenders','consultants','recruitment','missions','missions/eligible',
            'billing','billing/expenses','billing/contracts','billing/milestones',
            'billing/schedule','billing/receivables','billing/forecast','billing/planned-expenses',
            'direction','direction/reporting','accounts','audit','documents',
            'alerts','notifications','my-activity','client-portal',
        )
        for path in paths:
            with self.subTest(path=path):
                response = self.context.request.get('/api/admin/'+path)
                self.assertEqual(response.status, 401)
                self.assertNotIn('items', response.json())
        self.page.goto('/crm.html')
        expect(self.page.locator('#login')).to_be_visible()
        expect(self.page.locator('#workspace')).to_be_hidden()
        expect(self.page.locator('#supply-chain')).to_be_hidden()
        self.assertEqual(self.errors, [])


    def test_cockpit_dashboard(self):
        for i,need in enumerate(('Mission en régie','Data & IA')):
            server.RATE.clear()
            response=self.context.request.post('/api/requests',data={'nom':'Contact cockpit','org':f'Cockpit {i} fictif','email':f'cockpit{i}@example.invalid','besoin':need,'solution':'','message':'Fictif','consent':True,'website':''})
            self.assertEqual(response.status,201)
        self.seed('/api/admin/crm',{'company':'Cockpit gagné fictif','contact':'Contact fictif','email':'won@example.invalid','title':'Mission gagnée','mode':'CONSEIL','skills':'','consultant_id':'','next_action':'','followup':'','notes':'','status':'GAGNE'})
        self.activate('commercial.cockpit','COMMERCIAL')
        cockpit=self.page.locator('#cockpit')
        expect(cockpit.get_by_role('heading',name='Tableau de bord')).to_be_visible()
        expect(cockpit.locator('.kpi').filter(has_text='Demandes nouvelles')).to_contain_text('2')
        expect(cockpit.locator('.kpi').filter(has_text='Opportunités ouvertes')).to_contain_text('2')
        expect(cockpit.locator('.kpi').filter(has_text='Gagnées / en mission')).to_contain_text('1')
        expect(cockpit.get_by_role('img',name='Pipeline commercial',exact=False)).to_have_attribute('aria-label','Pipeline commercial : Prospect 2, Qualifié 0, Proposition 0, Négociation 0, Gagné 1, En mission 0, Terminé 0, Perdu 0')
        expect(cockpit.locator('.cockpit-list').first).to_contain_text('Cockpit 1 fictif · Data & IA')
        expect(cockpit.locator('.kpi').filter(has_text='Alertes')).to_have_count(0)
        self.assert_responsive('/connexion.html cockpit')
        cockpit.locator('.kpi').filter(has_text='Opportunités ouvertes').click()
        expect(self.page.locator('#kanban .kanban-card')).to_have_count(3)
        self.page.goto('/connexion.html')
        expect(cockpit.locator('.kpi').first).to_be_visible()
        self.page.locator('#logout').click()
        expect(self.page.locator('#login')).to_be_visible()
        expect(cockpit.locator('.kpi')).to_have_count(0)
        self.assertEqual(self.errors, [])

    def test_commercial_tasks_from_kanban(self):
        admin={'Authorization':'Bearer '+server.ADMIN_TOKEN}
        opp={'company':'Tâches fictives','contact':'','email':'','title':'Projet tâches','mode':'CONSEIL','skills':'','consultant_id':'','next_action':'','followup':'','notes':'','status':'PROSPECT'}
        self.assertEqual(self.context.request.post('/api/admin/crm',data=opp,headers=admin).status,201)
        self.page.goto('/crm.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        self.page.locator('#kanban').get_by_role('link',name='Nouvelle tâche pour Projet tâches').click()
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#task-opportunity option:checked')).to_have_text('Tâches fictives · Projet tâches')
        expect(self.page.locator('#task-form [name=title]')).to_be_focused()
        self.page.locator('#task-form [name=title]').fill('Appeler pour cadrage')
        self.page.locator('#task-form button').click()
        expect(self.page.locator('#notice')).to_have_text('Tâche ajoutée.')
        self.page.locator('#view').select_option('team')
        item=self.page.locator('.task-list li').filter(has_text='Appeler pour cadrage')
        expect(item).to_contain_text('Tâches fictives · Projet tâches')
        expect(self.page.get_by_role('heading',name='Aujourd’hui (1)')).to_be_visible()
        self.assert_responsive('/taches.html')
        item.get_by_role('button',name='Reporter à demain : Appeler pour cadrage').click()
        expect(self.page.get_by_role('heading',name='À venir (1)')).to_be_visible()
        self.page.locator('.task-list li').filter(has_text='Appeler pour cadrage').get_by_role('button',name='Marquer comme faite : Appeler pour cadrage').click()
        expect(self.page.locator('#task-groups')).to_contain_text('Aucune tâche à faire')
        self.page.locator('#state').select_option('done')
        expect(self.page.get_by_role('heading',name='Terminées (1)')).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_diary_owner_pages_and_opportunity_search(self):
        from test_business_routes import BusinessServer
        api=BusinessServer(self)
        with api.db() as db, db:
            for i in range(110):
                db.execute("INSERT INTO opportunities(id,company,contact,email,title,mode,skills,consultant_id,next_action,followup,notes,status) VALUES(?,?,'','','Titre fictif','CONSEIL','','','','','','PROSPECT')",(f'opp-{i:03}',f'Client {i:03}'))
                db.execute("INSERT INTO crm_tasks(id,title,kind,due_date,created_by) VALUES(?,?,'APPEL','2020-01-01','qa')",(f'task-{i:03}',f'Tâche {i:03}'))
            db.execute("UPDATE opportunities SET company='Énergie fictive' WHERE id='opp-109'")
            for i in range(30):
                db.execute("INSERT INTO appointments VALUES(?,'opp-000',?,?,?,'PLANIFIE',1,'ancien')",(f'rdv-{i:02}',f'Ancien {i:02}',f'2098-01-01T09:00:{i:02}+00:00',f'2098-01-01T10:00:{i:02}+00:00'))
        commercial,colleague=api.session('COMMERCIAL'),api.session('COMMERCIAL','collegue')
        self.context.add_cookies([{'name':'dsig_session','value':commercial,'url':api.origin}])
        self.page.goto(api.origin+'/appointments.html')
        expect(self.page.locator('#pages')).to_have_text('Page 1 · 30 rendez-vous')
        expect(self.page.locator('#rows section')).to_have_count(25)
        expect(self.page.locator('#opportunity-count')).to_contain_text('100 opportunités proposées sur 110')
        self.page.locator('#next').click()
        expect(self.page.locator('#rows section')).to_have_count(5)
        self.page.locator('#opportunity-search').fill('ENERGIE')
        choice=self.page.locator('#editor [name=opportunity_id]')
        expect(choice.locator('option')).to_have_count(1)
        expect(choice).to_have_value('opp-109')
        def schedule(title,owner):
            self.page.locator('#editor [name=owner_id]').select_option(label=owner)
            for name,value in {'title':title,'starts':'2099-05-01T09:00','ends':'2099-05-01T10:00'}.items():self.page.locator(f'#editor [name={name}]').fill(value)
            self.page.locator('#editor button').click()
        schedule('Réunion à moi','Moi')
        expect(self.page.locator('#notice')).to_have_text('Rendez-vous planifié.')
        schedule('Réunion en double','Moi')
        expect(self.page.locator('#notice')).to_contain_text('ce responsable a déjà un rendez-vous')
        schedule('Réunion du collègue','collegue')
        expect(self.page.locator('#notice')).to_have_text('Rendez-vous planifié.')
        self.page.locator('#prev').click()
        expect(self.page.locator('#rows section').filter(has_text='Réunion du collègue')).to_contain_text('Responsable : collegue')
        for page in ('appointments.html','taches.html'):
            self.page.goto(api.origin+'/'+page)
            expect(self.page.locator('#workspace')).to_be_visible()
            for width in (360,1440):
                self.page.set_viewport_size({'width':width,'height':900})
                self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth'),(page,width))
                if os.environ.get('DSIG_SHOTS'):self.page.screenshot(path=f"{os.environ['DSIG_SHOTS']}/{page}-{width}.png",full_page=True)
        self.page.locator('#view').select_option('team')
        expect(self.page.get_by_role('heading',name='En retard (110)')).to_be_visible()
        expect(self.page.locator('.task-list li')).to_have_count(50)
        self.page.locator('#next').click();self.page.locator('#next').click()
        expect(self.page.locator('#pages')).to_have_text('Page 3 · 110 tâche(s)')
        expect(self.page.locator('.task-list li')).to_have_count(10)
        self.page.goto(api.origin+'/taches.html?opportunity=opp-108')
        expect(self.page.locator('#task-opportunity')).to_have_value('opp-108')
        self.assertEqual(self.errors, [])

    def test_mobile_shell_and_installable_app(self):
        server.authentication.ATTEMPTS.clear()
        self.activate('commercial.mobile', 'COMMERCIAL')
        self.page.set_viewport_size({'width':390,'height':844})
        self.page.goto('/taches.html')
        expect(self.page.locator('#workspace')).to_be_visible()
        toggle=self.page.locator('.sidebar-toggle')
        expect(toggle).to_be_visible()
        expect(self.page.locator('#app-modules')).to_be_hidden()
        toggle.click()
        expect(toggle).to_have_attribute('aria-expanded','true')
        expect(self.page.locator('#app-modules a[href="crm.html"]')).to_be_visible()
        self.page.keyboard.press('Escape')
        expect(toggle).to_have_attribute('aria-expanded','false')
        expect(toggle).to_be_focused()
        bar=self.page.locator('.app-bottombar')
        expect(bar).to_be_visible()
        self.assertEqual(bar.locator('a').evaluate_all('(nodes) => nodes.map(a => a.textContent)'), ['Accueil','Tâches','CRM','Notifications'])
        expect(bar.locator('a[aria-current="page"]')).to_have_text('Tâches')
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        # Service worker: registered, and it never stores API responses (customer data).
        self.assertEqual(self.page.evaluate("navigator.serviceWorker.ready.then(r => r.active.scriptURL.endsWith('/sw.js'))"), True)
        self.page.reload()
        expect(self.page.locator('#workspace')).to_be_visible()
        cached=self.page.evaluate("caches.keys().then(keys => Promise.all(keys.map(k => caches.open(k).then(c => c.keys())))).then(all => all.flat().map(r => new URL(r.url).pathname))")
        self.assertIn('/offline.html', cached)
        self.assertFalse([url for url in cached if url.startswith('/api/')])
        self.page.set_viewport_size({'width':1280,'height':900})
        expect(toggle).to_be_hidden()
        expect(bar).to_be_hidden()
        expect(self.page.locator('#app-modules')).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_weekly_report_page(self):
        server.RATE.clear()
        self.assertEqual(self.context.request.post('/api/requests',data={'nom':'Contact rapport','org':'Rapport fictif','email':'rapport@example.invalid','besoin':'Projet au forfait','solution':'','message':'Fictif','consent':True,'website':''}).status,201)
        self.page.goto('/direction.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        self.page.get_by_role('link',name='Rapport hebdomadaire (CSV / PDF)').click()
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#report-kpis .kpi').filter(has_text='Demandes reçues')).to_contain_text('1')
        expect(self.page.locator('#need-rows')).to_contain_text('Projet au forfait')
        expect(self.page.locator('#next')).to_be_disabled()
        with self.page.expect_download() as download:
            self.page.locator('#export-csv').click()
        self.assertRegex(download.value.suggested_filename, r'^rapport-direction-\d{4}-W\d{2}\.csv$')
        self.assertIn('Demandes reçues;1', Path(download.value.path()).read_text(encoding='utf-8-sig'))
        self.page.locator('#previous').click()
        expect(self.page.locator('#report-kpis .kpi').filter(has_text='Demandes reçues')).to_contain_text('0')
        expect(self.page.locator('#next')).to_be_enabled()
        self.page.emulate_media(media='print')
        expect(self.page.locator('.report-toolbar')).to_be_hidden()
        expect(self.page.locator('#report-kpis')).to_be_visible()
        self.page.emulate_media(media='screen')
        self.assert_responsive('/rapport.html')
        self.assertNotIn('rapport@example.invalid', self.page.content())
        self.assertEqual(self.errors, [])

    def test_client_email_templates(self):
        admin={'Authorization':'Bearer '+server.ADMIN_TOKEN}
        server.RATE.clear()
        rid=self.context.request.post('/api/requests',data={'nom':'Awa Courriel','org':'Courriel fictif','email':'courriel@example.invalid','besoin':'Projet au forfait','solution':'','message':'Fictif','consent':True,'website':''}).json()['id']
        self.assertEqual(self.context.request.patch('/api/admin/requests/'+rid,data={'status':'QUALIFIEE','previous':'NOUVELLE'},headers=admin).status,200)
        self.assertEqual(self.context.request.post('/api/admin/requests/'+rid+'/convert',headers=admin).status,201)
        self.page.goto('/crm.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        self.page.locator('#kanban').get_by_role('link',name='Fiche client Courriel fictif').click()
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#composer')).to_be_visible()
        expect(self.page.locator('#manage-templates')).to_be_visible()
        self.page.locator('#compose-template').select_option(label='Relance (FR)')
        self.page.locator('#compose-preview').click()
        expect(self.page.locator('#compose-to')).to_have_value('courriel@example.invalid')
        expect(self.page.locator('#compose-subject')).to_have_value('DSIG — Suite à notre échange : Projet au forfait')
        expect(self.page.locator('#compose-body')).to_have_value(re.compile('^Bonjour Awa Courriel,'))
        self.page.locator('#compose-subject').fill('Relance ajustée')
        self.page.locator('#compose-message button').click()
        expect(self.page.locator('#notice')).to_contain_text('E-mail enregistré dans l’historique')
        expect(self.page.locator('#compose-mailto')).to_have_attribute('href',re.compile(r'^mailto:courriel%40example\.invalid\?subject=Relance%20ajust%C3%A9e&body=Bonjour'))
        expect(self.page.get_by_role('heading',name='E-mails préparés (1)')).to_be_visible()
        expect(self.page.locator('.timeline')).to_contain_text('E-mail préparé : Relance ajustée (bootstrap)')
        self.assert_responsive('/client.html composer')
        self.page.locator('#manage-templates').click()
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        self.page.get_by_role('button',name='Modifier le modèle Relance').first.click()
        self.page.locator('#editor [name=name]').fill('Relance douce')
        self.page.locator('#editor [name=body]').fill('Bonjour {nom}')
        self.page.locator('#editor button').first.click()
        expect(self.page.locator('#notice')).to_have_text('Modèle ou message invalide.')
        self.page.locator('#editor [name=body]').fill('Bonjour {contact},' + chr(10) + 'Petit rappel amical.' + chr(10) + '{commercial}')
        self.page.locator('#editor button').first.click()
        expect(self.page.locator('#notice')).to_have_text('Modèle enregistré.')
        expect(self.page.locator('#rows')).to_contain_text('Relance douce')
        self.assert_responsive('/modeles-email.html')
        self.assertEqual(self.errors, [])

    def test_client_360_sheet(self):
        admin={'Authorization':'Bearer '+server.ADMIN_TOKEN}
        server.RATE.clear()
        rid=self.context.request.post('/api/requests',data={'nom':'Contact fiche','org':'Fiche 360 fictive','email':'fiche@example.invalid','besoin':'Projet au forfait','solution':'','message':'Fictif','consent':True,'website':''}).json()['id']
        self.assertEqual(self.context.request.patch('/api/admin/requests/'+rid,data={'status':'QUALIFIEE','previous':'NOUVELLE'},headers=admin).status,200)
        self.assertEqual(self.context.request.post('/api/admin/requests/'+rid+'/convert',headers=admin).status,201)
        self.page.goto('/crm.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#kanban').get_by_role('link',name='Fiche client Fiche 360 fictive')).to_be_visible()
        self.page.locator('#org-rows').get_by_role('link',name='Fiche client Fiche 360 fictive').click()
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('h1')).to_have_text('Fiche 360 fictive')
        expect(self.page.locator('#client-kpis .kpi').filter(has_text='Opportunités ouvertes')).to_contain_text('1')
        expect(self.page.get_by_role('heading',name='Opportunités (1)')).to_be_visible()
        expect(self.page.get_by_role('heading',name='Demandes reçues (1)')).to_be_visible()
        timeline=self.page.locator('.timeline')
        expect(timeline).to_contain_text('Demande web : Projet au forfait (Contact fiche)')
        expect(timeline).to_contain_text('Projet au forfait → QUALIFIE')
        self.assert_responsive('/client.html')
        self.page.goto('/client.html?id=invalid')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#notice')).to_contain_text('Organisation non précisée')
        expect(self.page.locator('#workspace')).to_be_hidden()
        self.assertEqual(self.errors, [])

    def test_topbar_global_search(self):
        admin={'Authorization':'Bearer '+server.ADMIN_TOKEN}
        server.RATE.clear()
        rid=self.context.request.post('/api/requests',data={'nom':'Contact recherche','org':'Énergie Recherche fictive','email':'search@example.invalid','besoin':'Data & IA','solution':'','message':'Fictif','consent':True,'website':''}).json()['id']
        self.context.request.patch('/api/admin/requests/'+rid,data={'status':'QUALIFIEE','previous':'NOUVELLE'},headers=admin)
        self.assertEqual(self.context.request.post('/api/admin/requests/'+rid+'/convert',headers=admin).status,201)
        self.activate('commercial.search','COMMERCIAL')
        self.page.locator('#modules a[href="crm.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        expect(self.page.locator('header .topbar-role')).to_have_text('COMMERCIAL')
        search=self.page.get_by_role('searchbox',name='Recherche globale')
        self.page.keyboard.press('Control+k')
        expect(search).to_be_focused()
        search.fill('energie recherche')
        results=self.page.locator('#global-results')
        expect(results.get_by_role('link')).to_have_count(3)
        expect(results).to_contain_text('Organisation')
        expect(results).to_contain_text('Demande')
        self.page.keyboard.press('ArrowDown')
        expect(results.get_by_role('link').first).to_be_focused()
        self.page.keyboard.press('Escape')
        expect(results).to_be_hidden()
        expect(search).to_be_focused()
        search.fill('zz-introuvable')
        expect(results).to_contain_text('Aucun résultat')
        search.fill('energie recherche')
        results.get_by_role('link').filter(has_text='Organisation').click()
        expect(self.page.locator('h1')).to_have_text('Énergie Recherche fictive')
        expect(self.page.get_by_role('searchbox',name='Recherche globale')).to_be_visible()
        self.assert_responsive('/client.html topbar')
        self.assertEqual(self.errors, [])

    def test_price_grid_journey(self):
        from test_business_routes import BusinessServer
        api = BusinessServer(self)
        self.page.goto(api.origin + '/crm.html')
        self.page.locator('#token').fill(api.admin_token)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#price-rows')).to_contain_text('Aucun tarif enregistré')
        form = self.page.locator('#price-form')
        form.locator('[name=product_id]').select_option('makitiplus')
        form.locator('[name=currency]').select_option('EUR')
        for name, value in {'label': 'Standard', 'unit_price': '20', 'valid_from': '2020-01-01', 'valid_until': '2099-12-31'}.items():
            form.locator(f'[name={name}]').fill(value)
        form.get_by_role('button').click()
        rows = self.page.locator('#price-rows')
        expect(rows).to_contain_text('Proposé, à valider')
        rows.locator('summary').click()
        expect(rows.get_by_role('button', name='Utiliser dans la simulation')).to_have_count(0)
        rows.get_by_label('Motif de la décision').fill('Tarif fictif de recette')
        rows.get_by_role('button', name='Enregistrer la décision').click()
        expect(rows.locator('summary')).to_contain_text('Validé')
        rows.locator('summary').click()
        for width in (360, 1440):
            self.page.set_viewport_size({'width': width, 'height': 900})
            self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth>innerWidth+1'), width)
            if os.environ.get('DSIG_SHOTS'):
                self.page.locator('#grille-tarifaire').screenshot(path=f"{os.environ['DSIG_SHOTS']}/price-{width}.png")
        rows.get_by_role('button', name='Utiliser dans la simulation').click()
        expect(self.page.locator('#saas-form [name=unit_price]')).to_have_value('20.00')
        self.page.locator('#saas-form [name=quantity]').fill('3')
        self.page.locator('#saas-form').get_by_role('button', name='Simuler les revenus').click()
        expect(self.page.locator('#saas-results')).to_contain_text('60.00 EUR')
        self.assertEqual(self.errors, [])

    def test_kora_and_mobile_money_four_eyes(self):
        from test_business_routes import BusinessServer
        api = BusinessServer(self)
        env = patch.dict(os.environ, {'DSIG_KORA_SIGNING_KEY': 'ab' * 32}); env.start(); self.addCleanup(env.stop)
        chain = api.chain('e2e')
        people = {name: api.session(role, name) for name, role in (('comptable.fictif', 'COMPTABLE'), ('admin.fictif', 'ADMIN'))}

        def sign_in(name):
            self.context.clear_cookies()
            self.context.add_cookies([{'name': 'dsig_session', 'value': people[name], 'url': api.origin}])
            self.page.goto(api.origin + '/billing.html')
            expect(self.page.locator('#workspace')).to_be_visible()

        def shots(name):
            for width in (360, 1440):
                self.page.set_viewport_size({'width': width, 'height': 900})
                self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth>innerWidth+1'), width)
                if os.environ.get('DSIG_SHOTS'):
                    self.page.locator('#' + name).screenshot(path=f"{os.environ['DSIG_SHOTS']}/{name}-{width}.png")
            self.page.set_viewport_size({'width': 1280, 'height': 900})

        sign_in('comptable.fictif')
        mobile, kora = self.page.locator('#mobile-money'), self.page.locator('#kora')
        mobile.locator('[name=provider]').select_option('MTN_MOMO')
        mobile.locator('input[type=file]').set_input_files({'name': 'releve.csv', 'mimeType': 'text/csv', 'buffer':
            b'reference;date;montant;devise;facture\nTX-1;2020-02-10;150;EUR;I-e2e\nTX-2;2020-02-10;9;EUR;INCONNUE\n'})
        mobile.get_by_role('button', name='Importer le relevé').click()
        expect(mobile).to_contain_text('aucun encaissement enregistré : 1 à valider, 1 écart')
        expect(mobile.locator('#mobile-rows')).to_contain_text('aucune créance ne porte cette référence')
        expect(mobile.get_by_role('button', name='Valider et encaisser')).to_have_count(0)
        shots('mobile-money')
        sign_in('admin.fictif')
        mobile.get_by_label('Motif pour TX-1').fill('Relevé fictif vérifié')
        mobile.get_by_role('button', name='Valider et encaisser').click()
        expect(mobile).to_contain_text('Encaissement enregistré.')
        expect(self.page.locator('#rows')).to_contain_text('250')

        sign_in('comptable.fictif')
        kora.get_by_role('button', name='Préparer un lot').click()
        expect(kora).to_contain_text('Une autre personne doit l’approuver')
        kora.locator('summary').click()
        expect(kora.get_by_role('button', name='Approuver et signer')).to_have_count(0)
        sign_in('admin.fictif')
        kora.get_by_label('Motif de la décision sur le lot').fill('Contrôle fictif')
        kora.get_by_role('button', name='Approuver et signer').click()
        expect(kora).to_contain_text('Il n’a pas été transmis')
        kora.locator('summary').click()
        with self.page.expect_download() as download:
            kora.get_by_role('button', name='Télécharger le lot signé').click()
        envelope = json.loads(Path(download.value.path()).read_text())
        row = envelope['export']['items'][0]
        self.assertEqual((row['source_id'], row['balance'], envelope['export']['transfer_executed']), (chain['invoice'], '250', False))
        answer = dict(schema_version=1, source='KORA', correlation_id=envelope['correlation_id'], sha256=envelope['export']['sha256'],
                      items=[{'source_id': row['source_id'], 'currency': 'EUR', 'amount': '400', 'balance': '200'}])
        kora.locator('input[type=file]').set_input_files({'name': 'accuse.json', 'mimeType': 'application/json', 'buffer': json.dumps(answer).encode()})
        kora.get_by_role('button', name='Rapprocher l’accusé').click()
        expect(kora).to_contain_text('1 écart(s) avec le lot')
        kora.locator('summary').click()
        expect(kora).to_contain_text('I-e2e : solde différent, attendu 250, reçu 200')
        shots('kora')
        self.page.goto(api.origin + '/documents.html')
        expect(self.page.locator('#vault-usage')).to_contain_text('utilisés sur 20 Mio.')
        self.assert_responsive('/documents.html')
        self.assertEqual(self.errors, [])

    def test_crm_kanban_pipeline(self):
        base={'contact':'Contact fictif','email':'kanban@example.invalid','mode':'CONSEIL','skills':'Python','consultant_id':'','next_action':'Relancer','notes':''}
        first=self.seed('/api/admin/crm',{**base,'company':'Kanban A fictif','title':'Opportunité Kanban A','followup':'2020-01-01','status':'PROSPECT'})
        self.seed('/api/admin/crm',{**base,'company':'Kanban B fictif','title':'Opportunité Kanban B','followup':'','status':'QUALIFIE'})
        self.page.goto('/crm.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        board=self.page.locator('#kanban')
        expect(board.locator('.kanban-col')).to_have_count(8)
        prospect=board.locator('.kanban-col[data-status=PROSPECT]')
        card=prospect.locator('.kanban-card').filter(has_text='Opportunité Kanban A')
        expect(card).to_contain_text('En retard · 2020-01-01')
        # Keyboard-accessible move through the select.
        card.get_by_label('Déplacer Opportunité Kanban A vers une autre étape').select_option('PROPOSITION')
        expect(self.page.locator('#kanban-notice')).to_contain_text('déplacé vers Proposition')
        moved=board.locator('.kanban-col[data-status=PROPOSITION] .kanban-card').filter(has_text='Opportunité Kanban A')
        expect(moved).to_be_visible()
        expect(prospect.locator('.kanban-card')).to_have_count(0)
        # Drag and drop to another column.
        source=board.locator('.kanban-col[data-status=QUALIFIE] .kanban-card').filter(has_text='Opportunité Kanban B')
        source.drag_to(board.locator('.kanban-col[data-status=NEGOCIATION]'))
        expect(board.locator('.kanban-col[data-status=NEGOCIATION] .kanban-card').filter(has_text='Opportunité Kanban B')).to_be_visible()
        response=self.context.request.get('/api/admin/crm?status=PROPOSITION',headers={'Authorization':'Bearer '+server.ADMIN_TOKEN})
        item=next(x for x in response.json()['items'] if x['id']==first['id'])
        self.assertEqual((item['status'],item['version'],item['company'],item['followup']),('PROPOSITION',2,'Kanban A fictif','2020-01-01'))
        # Stale version is refused by the server and reported.
        stale=self.context.request.patch('/api/admin/crm/'+first['id'],data={**base,'company':'Kanban A fictif','title':'Opportunité Kanban A','followup':'2020-01-01','status':'GAGNE','version':1},headers={'Authorization':'Bearer '+server.ADMIN_TOKEN})
        self.assertEqual(stale.status,409)
        self.assert_responsive('/crm.html kanban')
        self.assertEqual(self.errors, [])

    def test_crm_score_and_acquisition(self):
        hostile='<img src=x onerror=alert(1)>'
        for i in range(2):
            server.RATE.clear()
            self.assertEqual(self.context.request.post('/api/requests',data={'nom':'Contact score','org':hostile,'email':f'score{i}@example.invalid','besoin':'Data & IA','solution':'','message':'Urgent','consent':True,'website':''}).status,201)
        self.page.goto('/crm.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        section=self.page.locator('#acquisition')
        expect(section.locator('#acquisition-status')).to_contain_text('2 demande(s) reçue(s)')
        expect(section.locator('.acquisition-card')).to_have_count(7)
        rates=section.get_by_role('region',name='Taux de conversion')
        expect(rates).to_contain_text('2 sur 2')
        expect(rates).to_contain_text('Non calculable')
        row=self.page.locator('#rows tr').first
        expect(row).to_contain_text(hostile)
        summary=row.locator('.lead-score summary')
        expect(summary).to_have_text('Score 26/100 · connu à 35 %')
        summary.focus(); self.page.keyboard.press('Enter')
        expect(row.locator('.lead-score')).to_contain_text('qualification humaine obligatoire')
        expect(row.locator('.lead-score')).to_contain_text('Informations manquantes')
        self.page.locator('#sort').select_option('score')
        expect(self.page.locator('#rows tr')).to_have_count(2)
        self.assert_responsive('/crm.html acquisition')
        # Empty period, refused period, unavailable service then retry.
        section.get_by_label('Du',exact=True).fill('2020-01-01'); section.get_by_label('Au',exact=True).fill('2020-01-02')
        section.get_by_role('button',name='Afficher').click()
        expect(section.locator('#acquisition-status')).to_contain_text('Aucune demande commerciale reçue')
        expect(section.locator('.acquisition-card')).to_have_count(0)
        section.get_by_label('Au',exact=True).fill('2022-01-02')
        section.get_by_role('button',name='Afficher').click()
        expect(section.locator('#acquisition-status')).to_contain_text('Période invalide')
        section.get_by_label('Au',exact=True).fill('2020-01-03')
        section.get_by_role('button',name='Réessayer').click()
        expect(section.locator('#acquisition-status')).to_contain_text('Aucune demande commerciale reçue')
        section.locator('#acquisition-preset').select_option('30')
        expect(section.locator('.acquisition-card')).to_have_count(7)
        self.page.locator('#logout').click()
        expect(section.locator('.acquisition-card')).to_have_count(0)
        self.page.goto('/admin.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#rows .lead-score summary').first).to_have_text('Score 26/100 · connu à 35 %')
        self.assert_responsive('/admin.html score')
        self.assertEqual(self.errors, [])

    def test_contract_renewal_alerts_and_notifications(self):
        from datetime import date, timedelta
        import notifications
        today=date.today()
        old_end=(today+timedelta(days=3)).isoformat()
        new_end=(today+timedelta(days=120)).isoformat()
        profile=self.seed('/api/admin/consultants',{'name':'Consultant V84 fictif','email':'v84@example.invalid','role':'Data Engineer','skills':'Python','location':'Guinée','experience':'5','availability':'Immédiate','notes':'','status':'DISPONIBLE'})
        opportunity=self.seed('/api/admin/crm',{'company':'Client V84 fictif','contact':'Contact fictif','email':'client84@example.invalid','title':'Renouvellement V84','mode':'REGIE','skills':'Python','consultant_id':'','next_action':'Relance fictive','followup':today.isoformat(),'notes':'','status':'QUALIFIE'})
        self.seed('/api/admin/crm',{'company':'Prospect relance V84','contact':'Contact fictif','email':'relance84@example.invalid','title':'Relance commerciale V84','mode':'CONSEIL','skills':'Python','consultant_id':'','next_action':'Relancer','followup':today.isoformat(),'notes':'','status':'QUALIFIE'})
        quote=self.seed('/api/admin/quotes',{'opportunity_id':opportunity['id'],'title':'Mission V84','scope':'Audit fictif','mode':'REGIE','currency':'EUR','days':'5','rate':'600','daily_cost':'400','expenses':'0','fixed_price':'0','status':'PROPOSE','valid_until':'2099-01-01','terms':'Recette fictive'})
        route='/api/admin/quotes/'+quote['id']
        for action in ('TRANSMIS','ACCEPTE'):
            response=self.context.request.post(route+'/transmission',data={'version':1,'action':action,'evidence':'Preuve fictive V84'},headers={'Authorization':'Bearer '+server.ADMIN_TOKEN})
            self.assertEqual(response.status,200,response.text())
        self.seed(route+'/contract',{'version':2,'reference':'V84-CONTRAT','signed_date':today.isoformat(),'evidence':'Signature fictive'})
        mission=self.seed('/api/admin/missions',{'quote_id':quote['id'],'consultant_id':profile['id'],'contract_ref':'V84-CONTRAT','start_date':today.isoformat(),'end_date':old_end})
        def logout():
            self.page.goto('/connexion.html')
            expect(self.page.locator('#workspace')).to_be_visible()
            self.page.locator('#logout').click()
            expect(self.page.locator('#login')).to_be_visible()
        def open_contract():
            mission_row=self.page.locator('#rows tr').filter(has_text='Mission V84')
            mission_row.locator('.row-actions summary').click()
            mission_row.get_by_role('button',name='Contrat / renouvellement').click()
            expect(self.page.get_by_role('heading',name='Contrat et renouvellements')).to_be_visible()

        self.activate('projet.v84','PROJET')
        self.page.locator('#modules a[href="missions.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        open_contract()
        form=self.page.locator('form').filter(has=self.page.get_by_role('button',name='Soumettre le renouvellement'))
        for key,value in {'new_end':new_end,'reference':'V84-AVENANT','reason':'Prolongation fictive'}.items():
            form.locator('[name='+key+']').fill(value)
        form.get_by_role('button',name='Soumettre le renouvellement').click()
        expect(self.page.locator('#notice')).to_contain_text('Renouvellement soumis')
        expect(form).to_be_hidden()
        expect(self.page.get_by_text('V84-AVENANT',exact=False)).to_contain_text('SOUMIS')
        expect(self.page.get_by_role('button',name='VALIDE',exact=True)).to_have_count(0)
        response=self.context.request.get('/api/admin/missions/'+mission['id']+'/renewals',headers={'Authorization':'Bearer session'})
        self.assertEqual(response.status,200)
        renewal=response.json()['items'][0]
        denial=self.context.request.patch('/api/admin/missions/'+mission['id']+'/renewals/'+renewal['id'],data={'status':'VALIDE'},headers={'Authorization':'Bearer session'})
        self.assertEqual(denial.status,403)
        logout()

        self.activate('admin.v84','ADMIN')
        expect(self.page.locator('#modules a')).to_have_count(0)
        self.page.locator('#mfa-setup [name=password]').fill(self.password)
        self.page.locator('#mfa-setup button').click()
        expect(self.page.locator('#mfa-pending')).to_be_visible()
        secret=self.page.locator('#secret').input_value()
        self.page.locator('#mfa-confirm [name=code]').fill(server.authentication.totp(secret,int(time.time())//30))
        self.page.locator('#mfa-confirm button').click()
        expect(self.page.locator('#recovery')).to_be_visible()
        code=self.page.locator('#recovery-codes').inner_text().splitlines()[0]
        self.page.locator('#dismiss-recovery').click()
        self.login('admin.v84',code)
        self.page.locator('#modules a[href="alerts.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#kind').select_option('RELANCE')
        self.page.locator('#filter button').click()
        expect(self.page.locator('#rows tr').filter(has_text='Relance commerciale V84')).to_be_visible()
        # CONTRAT and RENOUVELLEMENT alerts share the V84-CONTRAT label: wait for each filter to apply.
        contract_rows=self.page.locator('#rows tr').filter(has_text='V84-CONTRAT')
        expect(contract_rows).to_have_count(0)
        self.page.locator('#kind').select_option('RENOUVELLEMENT')
        self.page.locator('#filter button').click()
        expect(contract_rows).to_have_count(1)
        pending=contract_rows
        expect(pending).to_contain_text('RENOUVELLEMENT')
        expect(pending).to_contain_text('Décision en attente')
        # Run the internal scheduler on this isolated database, twice.
        with server.connect() as db:
            self.assertGreater(notifications.run(db,today),0)
            self.assertEqual(notifications.run(db,today),0)
        pending.get_by_role('link',name='Consulter').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        open_contract()
        history=self.page.get_by_text('V84-AVENANT',exact=False)
        history.get_by_role('button',name='VALIDE',exact=True).click()
        expect(history).to_contain_text('VALIDE')
        expect(self.page.locator('#notice')).to_contain_text('Renouvellement traité')
        expect(self.page.locator('#rows')).to_contain_text(new_end)
        self.page.locator('.app-sidebar a[href="alerts.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#kind').select_option('RENOUVELLEMENT')
        self.page.locator('#filter button').click()
        expect(self.page.locator('#rows')).to_contain_text('Aucune alerte')
        self.page.locator('#kind').select_option('CONTRAT')
        self.page.locator('#filter button').click()
        expect(self.page.locator('#rows')).to_contain_text('Aucune alerte')
        with server.connect() as db:
            notifications.run(db,today)
        self.page.locator('.app-sidebar a[href="notifications.html"]').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        self.page.locator('#state').select_option('all')
        self.page.locator('#filter button').click()
        resolved=self.page.locator('#rows tr').filter(has_text='RENOUVELLEMENT').filter(has_text='V84-CONTRAT')
        expect(resolved).to_contain_text('Résolue')
        resolved.get_by_role('button',name='Marquer comme lue').click()
        expect(resolved).to_contain_text('Résolue / Lue')
        expect(resolved.get_by_role('button',name='Marquer comme lue')).to_have_count(0)
        logout()
        self.assertEqual(self.errors, [])

    def test_phone_sections_open_one_by_one(self):
        from test_business_routes import BusinessServer
        api = BusinessServer(self)
        api.chain('mobile')
        for page_name, link, content, limit in (('billing', '#creances', '#invoice', 6000), ('crm', '#saas-simulation', '#saas-form', 6000)):
            with self.subTest(page=page_name):
                self.page.set_viewport_size({'width': 360, 'height': 800})
                self.page.goto(f'{api.origin}/{page_name}.html')
                self.page.locator('#token').fill(api.admin_token)
                self.page.locator('#login-form button').click()
                expect(self.page.locator('#workspace')).to_be_visible()
                height = self.page.evaluate('document.documentElement.scrollHeight')
                print(json.dumps({'page': page_name, 'phone_height': height}))
                self.assertLess(height, limit)
                expect(self.page.locator(content)).to_be_hidden()
                self.page.locator(f'.workflow-nav a[href="{link}"]').click()
                expect(self.page.locator(content)).to_be_visible()
                toggle = self.page.locator(f'{link} .section-toggle')
                expect(toggle).to_have_attribute('aria-expanded', 'true')
                # A tap leaves :hover on the title: it must keep the page background, not the one of action buttons.
                toggle.hover()
                toggle.evaluate('async e=>{await new Promise(requestAnimationFrame);await Promise.all(e.getAnimations().map(a=>a.finished))}')
                expect(toggle).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
                toggle.focus()
                self.page.keyboard.press('Enter')
                expect(self.page.locator(content)).to_be_hidden()
                # Closing at once must last: the hashchange of the same click arrives later.
                self.page.evaluate('''async link=>{
                    history.replaceState(null,'',location.pathname);
                    const late=new Promise(done=>addEventListener('hashchange',()=>setTimeout(done),{once:true}));
                    document.querySelector(`.workflow-nav a[href="${link}"]`).click();
                    document.querySelector(`${link} .section-toggle`).click();
                    await late}''', link)
                expect(toggle).to_have_attribute('aria-expanded', 'false')
                expect(self.page.locator(content)).to_be_hidden()
                self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth>innerWidth+1'))
                if os.environ.get('DSIG_SHOTS'):
                    self.page.screenshot(path=f"{os.environ['DSIG_SHOTS']}/{page_name}-360.png", full_page=True)
                self.page.set_viewport_size({'width': 1280, 'height': 900})
                expect(self.page.locator(content)).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_consultant_live_search_and_server_pagination(self):
        for i in range(12):
            self.seed('/api/admin/consultants', {
                'name':f'V109 Profil {i:02d}','email':f'v109-{i}@example.invalid',
                'role':'Data Engineer','skills':'Python','location':'Conakry',
                'experience':'5','availability':'','notes':'','status':'DISPONIBLE'})
        self.page.goto('/consultants.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        rows = self.page.locator('#rows tr')
        expect(rows).to_have_count(10)
        self.page.locator('#next').click()
        expect(rows).to_have_count(2)
        self.page.locator('#search').fill('11')
        expect(rows).to_have_count(1)
        expect(rows).to_contain_text('V109 Profil 11')
        expect(self.page.locator('#prev')).to_be_disabled()
        self.page.locator('#search').clear()
        self.page.locator('#page-size').select_option('25')
        expect(rows).to_have_count(12)
        self.assert_responsive('consultants')
        self.assertEqual(self.errors, [])

    def test_consultant_account_picker_and_pagination(self):
        profile = self.seed('/api/admin/consultants', {
            'name':'REC V89 Consultant','email':'v89@example.invalid','role':'Data Engineer',
            'skills':'Python','location':'Conakry','experience':'5','availability':'',
            'notes':'','status':'DISPONIBLE'})
        for i in range(26):
            self.seed('/api/admin/accounts', {'username':f'v89-user-{i:02d}','role':'RH','consultant_id':''})
        self.page.goto('/accounts.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        pager = self.page.locator('[aria-label="Pagination rows"]')
        expect(pager).to_be_visible()
        expect(self.page.locator('#rows tr:visible')).to_have_count(10)
        pager.get_by_role('button',name='Suivant').click()
        expect(self.page.locator('#rows tr:visible')).to_have_count(10)
        pager.get_by_role('button',name='Suivant').click()
        expect(self.page.locator('#rows tr:visible')).to_have_count(6)
        search = pager.get_by_role('searchbox',name='Rechercher dans rows')
        search.fill('V89-USER-05')
        expect(self.page.locator('#rows tr:visible')).to_have_count(1)
        expect(self.page.locator('#rows tr:visible')).to_contain_text('v89-user-05')
        expect(pager.get_by_role('button',name='Précédent')).to_be_disabled()
        search.fill('05')
        expect(self.page.locator('#rows tr:visible')).to_have_count(1)
        search.fill('r')
        expect(self.page.locator('#rows tr:visible')).to_have_count(10)
        search.fill('Supprimer')
        expect(self.page.locator('#rows tr:visible')).to_have_count(0)
        search.fill('aucun-compte-v91')
        expect(self.page.locator('#rows tr:visible')).to_have_count(0)
        expect(pager.get_by_role('status')).to_contain_text('Aucun résultat')
        search.clear()
        expect(self.page.locator('#rows tr:visible')).to_have_count(10)
        size = pager.get_by_role('combobox',name='Éléments par page')
        size.select_option('10')
        expect(self.page.locator('#rows tr:visible')).to_have_count(10)
        size.select_option('50')
        expect(self.page.locator('#rows tr:visible')).to_have_count(26)
        size.select_option('25')
        self.page.locator('#create [name=username]').fill('rec-v89-consultant')
        self.page.locator('#create [name=role]').select_option('CONSULTANT')
        expect(self.page.locator('#consultant-id option')).to_have_count(2)
        self.page.locator('#consultant-id').select_option(profile['id'])
        self.page.locator('#create button[type=submit]').click()
        expect(self.page.locator('#notice')).to_have_text('Compte créé.')
        with server.connect() as db:
            self.assertEqual(db.execute('SELECT consultant_id FROM accounts WHERE username=?',('rec-v89-consultant',)).fetchone()[0],profile['id'])
        for width in (360, 768, 1280):
            self.page.set_viewport_size({'width':width,'height':844})
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        self.assertEqual(self.errors, [])

    def test_account_lifecycle_archive_and_delete(self):
        self.seed('/api/admin/accounts', {'username':'unused.v103','role':'RH','consultant_id':''})
        used = self.seed('/api/admin/accounts', {'username':'used.v103','role':'RH','consultant_id':''})
        response=self.context.request.post('/api/auth/activate',data={'username':'used.v103','key':used['key'],'password':self.password})
        self.assertEqual(response.status,200)
        self.page.goto('/accounts.html')
        self.page.locator('#token').fill(server.ADMIN_TOKEN)
        self.page.locator('#login-form button').click()
        expect(self.page.locator('#workspace')).to_be_visible()
        fresh=self.page.locator('#rows tr').filter(has_text='unused.v103')
        historical=self.page.locator('#rows tr').filter(has_text='used.v103').filter(has_not_text='unused.v103')
        expect(historical.locator('option[value=DELETE]')).to_be_disabled()
        expect(fresh.get_by_role('button')).to_be_disabled()
        fresh.get_by_role('combobox').select_option('DELETE')
        expect(fresh).to_have_count(1)
        self.page.once('dialog',lambda dialog:dialog.dismiss())
        fresh.get_by_role('button').click()
        expect(fresh).to_have_count(1)
        self.page.once('dialog',lambda dialog:dialog.accept())
        fresh.get_by_role('button').click()
        expect(self.page.locator('#notice')).to_have_text('Compte supprimé.')
        expect(fresh).to_have_count(0)
        self.page.once('dialog',lambda dialog:dialog.accept())
        historical.get_by_role('combobox').select_option('ARCHIVE')
        historical.get_by_role('button').click()
        expect(self.page.locator('#notice')).to_have_text('Compte archivé. Historique conservé.')
        expect(historical).to_contain_text('Archivé')
        expect(historical.get_by_role('button')).to_have_count(0)
        self.assert_responsive('accounts.html')
        self.assertEqual(self.errors,[])


if __name__ == '__main__':
    unittest.main()
