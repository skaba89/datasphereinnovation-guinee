"""Private CMS in a real browser: the whole article life cycle through the screens, against the real server.

Set DSIG_SHOTS to a directory to keep screenshots.
"""
import base64
import hmac
import json
import os
import pathlib
import re
import socket
import struct
import subprocess
import tempfile
import time
import unittest

from playwright.sync_api import expect, sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
ACCOUNTS = {'alice': 'editor', 'dave': 'editor', 'bob': 'reviewer', 'admin': 'administrator'}


def totp(secret, step):
    digest = hmac.new(secret, struct.pack('>Q', step), 'sha1').digest()
    return '%06d' % ((struct.unpack('>I', digest[digest[-1] & 15:][:4])[0] & 0x7fffffff) % 10 ** 6)


class PrivateCmsJourney(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = pathlib.Path(directory.name)
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        self.origin = f'https://127.0.0.1:{port}'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=127.0.0.1', '-addext',
                        'subjectAltName=IP:127.0.0.1', '-keyout', self.dir / 'tls.key', '-out', self.dir / 'tls.crt'], check=True, capture_output=True)
        (self.dir / 'tls.key').chmod(0o600)
        names = {'state_dir': 'state', 'output_dir': 'output', 'tls_key_file': 'tls.key', 'tls_cert_file': 'tls.crt', 'mfa_key_file': 'mfa.key'}
        (self.dir / 'cms.json').write_text(json.dumps({'port': port, 'mfa_key_id': 'v1', **{k: str(self.dir / v) for k, v in names.items()}}))
        self.cli('init')
        self.secrets = {}
        for user, role in ACCOUNTS.items():
            self.cli('add-account', '--id', user, '--role', role, text=f'phrase-de-test-{user}\n')
            self.enroll(user)
        self.server = self.spawn('start')
        self.addCleanup(self.stop)
        self.assertIn('CMS privé prêt', self.server.stdout.readline())

    def spawn(self, *args):
        return subprocess.Popen(['node', ROOT / 'scripts/cms-server.mjs', *args, '--config', self.dir / 'cms.json'],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def cli(self, *args, text=''):
        process = self.spawn(*args)
        out, _ = process.communicate(text, timeout=60)
        self.assertEqual(process.returncode, 0, out)

    def enroll(self, user):
        file = self.dir / f'{user}.uri'
        process = self.spawn('enroll-mfa', '--id', user, '--secret-file', str(file))
        self.assertIn('Secret écrit', process.stdout.readline())
        secret = re.search(r'secret=([A-Z2-7]+)', file.read_text())[1]
        self.secrets[user] = base64.b32decode(secret + '=' * (-len(secret) % 8))
        out, _ = process.communicate(totp(self.secrets[user], int(time.time()) // 30) + '\n', timeout=60)
        self.assertEqual(process.returncode, 0, out)

    def stop(self):
        self.server.terminate()
        self.server.communicate(timeout=20)

    def shot(self, page, name):
        if os.environ.get('DSIG_SHOTS'):
            page.screenshot(path=os.path.join(os.environ['DSIG_SHOTS'], f'cms-{name}.png'), full_page=True)

    def open_session(self, browser, user, width=1280):
        # The test certificate is self-signed; every request stays on the local server.
        context = browser.new_context(viewport={'width': width, 'height': 900}, ignore_https_errors=True)
        page = context.new_page()
        page.set_default_timeout(20000)
        page.on('pageerror', lambda error: self.errors.append(str(error)))
        page.on('console', lambda message: self.errors.append(message.text) if 'Content Security Policy' in message.text else None)
        page.goto(self.origin + '/cms/articles')
        page.wait_for_url('**/cms/login')
        page.fill('#identity', user)
        page.fill('#password', f'phrase-de-test-{user}')
        page.fill('#otp', totp(self.secrets[user], int(time.time()) // 30))
        page.click('#login button[type=submit]')
        page.click('text=Ouvrir l’atelier des articles')
        expect(page.locator('#actor')).to_contain_text(user)
        return page

    def fill(self, page, title):
        for index, suffix in enumerate(('', ' EN')):
            panel = page.locator('#languages > fieldset').nth(index)
            panel.get_by_label('Titre', exact=True).fill(title + suffix)
            panel.get_by_label('Description').fill('Description de test')
            panel.get_by_label('Titre de section').fill('Première section')
            panel.get_by_label('Contenu').fill('Contenu de test\nsur deux lignes')

    def status(self, page, text):
        expect(page.locator('#status')).to_contain_text(text)

    def reload(self, page):
        page.reload()
        page.click('#articles button')

    def test_article_life_cycle(self):
        self.errors = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get('DSIG_TEST_CHROMIUM') or None)
            alice = self.open_session(browser, 'alice')
            self.assertFalse(alice.locator('#show-audit').is_visible())
            alice.click('#new')
            alice.fill('#slug', 'article-navigateur')
            self.fill(alice, 'Première version')
            self.shot(alice, '1-redaction')
            alice.click('text=Enregistrer le brouillon')
            self.status(alice, 'Brouillon enregistré')

            # Dave and Alice edit the same version: the second save is refused and the text is kept.
            dave = self.open_session(browser, 'dave')
            dave.click('#articles button')
            dave.click('text=Modifier')
            self.status(dave, 'Texte chargé')
            alice.click('text=Modifier')
            self.status(alice, 'Texte chargé')
            self.fill(alice, 'Version d’Alice')
            alice.click('text=Enregistrer le brouillon')
            self.status(alice, 'Brouillon enregistré')
            self.fill(dave, 'Version de Dave')
            dave.click('text=Enregistrer le brouillon')
            expect(dave.locator('#conflict')).to_contain_text('alice a enregistré la version')
            self.assertEqual(dave.locator('#languages').get_by_label('Titre', exact=True).first.input_value(), 'Version de Dave')
            self.shot(dave, '2-conflit')
            dave.once('dialog', lambda dialog: dialog.accept())
            dave.click('#cancel')

            self.reload(alice)
            alice.click('text=Envoyer en revue')
            self.status(alice, 'envoyée en revue')
            self.assertEqual(alice.get_by_role('button', name='Approuver').count(), 0)

            bob = self.open_session(browser, 'bob')
            bob.click('#articles button')
            bob.get_by_role('button', name='Aperçu').first.click()
            expect(bob.locator('#preview-languages article').first).to_contain_text('Version d’Alice')
            bob.get_by_role('button', name='Demander une correction').click()
            bob.fill('#reason', 'Préciser la source')
            bob.click('#decision-confirm')
            self.status(bob, 'Correction demandée')

            self.reload(alice)
            expect(alice.locator('#versions')).to_contain_text('Préciser la source')
            alice.click('text=Modifier')
            self.status(alice, 'Texte chargé')
            self.fill(alice, 'Version corrigée')
            alice.click('text=Enregistrer le brouillon')
            self.status(alice, 'Brouillon enregistré')
            alice.click('text=Envoyer en revue')
            self.status(alice, 'envoyée en revue')
            self.reload(bob)
            bob.get_by_role('button', name='Approuver').click()
            bob.click('#decision-confirm')
            self.status(bob, 'Version approuvée')
            self.shot(bob, '3-revue')

            admin = self.open_session(browser, 'admin')
            expect(admin.locator('.scope')).to_contain_text('n’est pas modifié')
            admin.click('#articles button')
            admin.get_by_role('button', name='Publier localement').click()
            admin.click('#decision-confirm')
            self.status(admin, 'Le site public n’est pas modifié')
            published = self.dir / 'output/current/pages/article-navigateur.fr.html'
            self.assertIn('<h1>Version corrigée</h1>', published.read_text())

            # Second version, then back to the first.
            alice.click('text=Modifier')
            self.status(alice, 'Texte chargé')
            self.fill(alice, 'Version suivante')
            alice.click('text=Enregistrer le brouillon')
            self.status(alice, 'Brouillon enregistré')
            alice.click('text=Envoyer en revue')
            self.status(alice, 'envoyée en revue')
            self.reload(bob)
            bob.get_by_role('button', name='Approuver').click()
            bob.click('#decision-confirm')
            self.status(bob, 'Version approuvée')
            self.reload(admin)
            admin.get_by_role('button', name='Publier localement').click()
            admin.click('#decision-confirm')
            self.status(admin, 'publiée localement')
            self.assertIn('<h1>Version suivante</h1>', published.read_text())
            admin.get_by_role('button', name='Revenir à cette version').click()
            admin.fill('#reason', 'Erreur dans la dernière version')
            admin.click('#decision-confirm')
            self.status(admin, 'rétablie localement')
            self.assertIn('<h1>Version corrigée</h1>', published.read_text())
            self.shot(admin, '4-retour')
            admin.click('#show-audit')
            expect(admin.locator('#audit-events li').first).to_contain_text('Retour à cette version')

            for width in (360, 768, 1440):
                with self.subTest(width=width):
                    admin.set_viewport_size({'width': width, 'height': 900})
                    admin.click('#articles button')
                    self.assertLessEqual(admin.evaluate('document.documentElement.scrollWidth'), width)
                    if width == 360:
                        self.shot(admin, '5-mobile')
            admin.click('#logout')
            admin.wait_for_url('**/cms/login')
            browser.close()
        self.assertEqual(self.errors, [])


if __name__ == '__main__':
    unittest.main()
