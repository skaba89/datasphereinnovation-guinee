"""Local rehearsal of the public contact journey: python scripts/preview_public_contact.py [--port 8095] [--collection]

Loopback only, fictitious data only. It serves the private preview of the website and the real contact
service code with a throwaway key and database, both deleted on exit. Notifications go to a test mailbox
(a list printed here): no email provider and no CRM is ever contacted.
"""
import argparse
import http.server
import os
import pathlib
import subprocess
import sys
import tempfile

from cryptography.fernet import Fernet

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import contact_service  # noqa: E402


class Rehearsal:
    builder = 'preview-public-contact.mjs'
    builder_args = []
    settings = {}

    def handler(self, base):
        return base

    def __init__(self, port=0):
        self.tmp = tempfile.TemporaryDirectory()
        site = pathlib.Path(self.tmp.name) / 'site'
        policy = subprocess.run(['node', str(ROOT / 'scripts' / self.builder), str(site), *self.builder_args],
                                check=True, capture_output=True, text=True).stdout.strip()
        self.mailbox = []

        class Handler(contact_service.Handler, http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                http.server.SimpleHTTPRequestHandler.__init__(self, *args, directory=str(site), **kwargs)

            def do_GET(self):
                http.server.SimpleHTTPRequestHandler.do_GET(self)

            def end_headers(self):
                self.send_header('Content-Security-Policy', policy)
                super().end_headers()

        self.http = contact_service.BoundedServer(('127.0.0.1', port), self.handler(Handler))
        self.url = f'http://127.0.0.1:{self.http.server_port}/'
        os.environ.update({'DSIG_CONTACT_DB': str(pathlib.Path(self.tmp.name) / 'contact.sqlite3'),
                           'DSIG_CONTACT_KEY': Fernet.generate_key().decode(), 'DSIG_CONTACT_ENABLED': '1',
                           'DSIG_CONTACT_ORIGIN': self.url.rstrip('/'), 'DSIG_TRUSTED_HOPS': '2', **self.settings})

    def notify(self):
        """Deliver pending notifications to the test mailbox."""
        def deliver(config, rid, subject, text):
            self.mailbox.append({'to': config['recipients'], 'subject': subject, 'text': text})
            return 'test-' + rid
        return contact_service.notify({'recipients': ['boite-test@example.invalid']}, deliver=deliver)

    def close(self):
        self.http.server_close()
        self.tmp.cleanup()


class CollectionRehearsal(Rehearsal):
    """V365 design: the form is on the contact pages (/contact.html, /contact-us.html)."""
    builder_args = ['--collection']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8095)
    parser.add_argument('--collection', action='store_true', help='V365 design, form on /contact.html')
    args = parser.parse_args()
    rehearsal = (CollectionRehearsal if args.collection else Rehearsal)(args.port)
    print(f'Aperçu privé : {rehearsal.url}{"contact.html" if args.collection else "offres-saas.html"}  (Ctrl+C pour tout effacer)')
    try:
        rehearsal.http.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        rehearsal.notify()
        for mail in rehearsal.mailbox:
            print('Boîte de test :', mail['subject'])
        rehearsal.close()


if __name__ == '__main__':
    main()
