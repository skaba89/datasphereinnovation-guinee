"""Private preview of the home page with its four-field form: python3 scripts/preview_public_signature.py [--port 8096]

Loopback only. Requests go through the REAL contact service code (validation, honeypot, rate limit, encryption),
with a throwaway key and database deleted on exit. Only reserved fictitious addresses are accepted.
No email provider, no CRM and no public website is ever contacted.
"""
import argparse
import io
import json
import pathlib
import re
import signal
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from preview_public_contact import Rehearsal, contact_service  # noqa: E402

FICTITIOUS = re.compile(r'[^\s@]+@(?:[a-z0-9-]+\.)*(?:example\.(?:com|org|net)|example|test|invalid)', re.I)
REFUSED = {'fr': 'Aperçu : utilisez une adresse fictive, par exemple nom@example.com.',
           'en': 'Preview: use a fictitious address such as name@example.com.'}


class SignatureRehearsal(Rehearsal):
    builder = 'preview-public-signature.mjs'
    settings = {'DSIG_CONTACT_SHORT_FORM': '1'}

    def handler(self, base):
        root = pathlib.Path(self.tmp.name) / 'site'

        class Handler(base):
            def end_headers(self):
                self.send_header('X-Robots-Tag', 'noindex')
                super().end_headers()

            def do_GET(self):
                # Same rule as deploy/public/Caddyfile: an address without .html leads to its canonical page.
                path, _, query = self.path.partition('?')
                if re.fullmatch(r'/[a-z0-9-]+', path) and (root / (path[1:] + '.html')).is_file():
                    self.send_response(301)
                    self.send_header('Location', path + '.html' + ('?' + query if query else ''))
                    self.send_header('Content-Length', '0')
                    return self.end_headers()
                return super().do_GET()

            def do_POST(self):
                length = self.headers.get('Content-Length', '')
                if not length.isascii() or not length.isdigit() or int(length) > contact_service.MAX_BODY:
                    return self.reply(400, {'error': 'Demande invalide.'})
                raw = self.rfile.read(int(length))
                try:
                    data = json.loads(raw)
                    email, language = str(data['email']).strip(), 'en' if data.get('language') == 'en' else 'fr'
                except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
                    return self.reply(400, {'error': 'Demande invalide.'})
                if '@' in email and not FICTITIOUS.fullmatch(email):
                    return self.reply(400, {'error': REFUSED[language]})
                if email.lower().startswith('panne@'):
                    return self.reply(503, {'error': 'Panne simulée.'})
                self.rfile = io.BytesIO(raw)
                return super().do_POST()

        return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8096)
    rehearsal = SignatureRehearsal(parser.parse_args().port)
    for name in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(name, lambda *_: sys.exit(0))
    print(f'Aperçu privé : {rehearsal.url}  (Ctrl+C pour arrêter et tout effacer)\n'
          'Adresses fictives : nom@example.com (confirmation), panne@example.com (échec d’envoi).\n'
          'Limite réelle du service : 5 demandes par 10 minutes, puis « Trop de demandes ».', flush=True)
    try:
        rehearsal.http.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        rehearsal.close()


if __name__ == '__main__':
    main()
