"""Tender PDF: page citations, unreadable or hostile files, and a reader that never sees the server's secrets."""
import base64
import os
import subprocess
import sys
import unittest
import zlib
from unittest.mock import patch

import antivirus
import tender_pdf
from test_business_routes import BusinessServer

PAGES = [['RÈGLEMENT DE LA CONSULTATION DAO-2027-04', 'Date limite de remise des offres : 15 mars 2027'],
         ['Pièces à fournir :', '- Attestation fiscale en cours', 'de validité', '- Copie du RCCM'],
         [], ['Le soumissionnaire doit proposer un hébergement', 'situé en Guinée.']]


def pdf(pages, *, flate=False, raw=None):
    """A minimal real PDF: one Helvetica line per entry."""
    objects = ['<< /Type /Catalog /Pages 2 0 R >>'.encode(), b'', b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>']
    kids = []
    for lines in pages:
        text = b'BT /F1 11 Tf 14 TL 50 780 Td ' + b' '.join(
            b'(' + line.encode('cp1252').replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)') + b') Tj T*' for line in lines) + b' ET'
        text = raw or text
        head = b'/Filter /FlateDecode ' if flate else b''
        text = zlib.compress(text, 9) if flate else text
        objects.append(b'<< ' + head + b'/Length %d >>\nstream\n' % len(text) + text + b'\nendstream')
        objects.append(b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>' % len(objects))
        kids.append(b'%d 0 R' % len(objects))
    objects[1] = b'<< /Type /Pages /Kids [' + b' '.join(kids) + b'] /Count %d >>' % len(kids)
    out, offsets = b'%PDF-1.4\n', []
    for number, content in enumerate(objects, 1):
        offsets.append(len(out))
        out += b'%d 0 obj\n' % number + content + b'\nendobj\n'
    table = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1) + b''.join(b'%010d 00000 n \n' % x for x in offsets)
    return out + b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF' % (len(objects) + 1, table)


class ReaderTests(unittest.TestCase):
    def test_pages_and_cut_sentences(self):
        texts, truncated = tender_pdf.pages(pdf(PAGES))
        self.assertEqual((len(texts), truncated, texts[2]), (4, False, ''))
        self.assertIn('- Attestation fiscale en cours de validité\n- Copie du RCCM', texts[1])
        self.assertIn('hébergement situé en Guinée.', texts[3])

    def test_unreadable_files_are_refused(self):
        for data, words in ((b'%PDF-1.4 nothing', 'illisible'), (pdf([[], []]), 'numérisé')):
            with self.subTest(words=words), self.assertRaisesRegex(tender_pdf.Refused, words):
                tender_pdf.pages(data)

    def test_password(self):
        import io
        import pypdf
        writer = pypdf.PdfWriter(clone_from=io.BytesIO(pdf(PAGES)))
        writer.encrypt('fictif', algorithm='AES-256')
        out = io.BytesIO()
        writer.write(out)
        with self.assertRaisesRegex(tender_pdf.Refused, 'mot de passe'):
            tender_pdf.pages(out.getvalue())

    def test_long_documents_say_so(self):
        with patch.object(tender_pdf, 'MAX_PAGES', 300):
            texts, truncated = tender_pdf.pages(pdf([['Page']] * 301))
        self.assertEqual((len(texts), truncated), (300, True))

    def test_decompression_bomb_stops_in_the_reader(self):
        bomb = pdf([['x']], flate=True, raw=b' ' * (600 * 1024 * 1024))
        self.assertLess(len(bomb), tender_pdf.MAX_BYTES)
        with self.assertRaises(tender_pdf.Refused):
            tender_pdf.pages(bomb)
        self.assertEqual(len(tender_pdf.pages(pdf(PAGES))[0]), 4)  # the slot is free again

    def test_reader_gets_no_secret(self):
        seen = {}
        real = subprocess.run

        def spy(command, **options):
            seen.update(options['env'])
            return real(command, **options)
        with patch.dict(os.environ, {'DSIG_DOCUMENT_KEY': 'secret-fictif', 'DSIG_BACKUP_KEY': 'secret-fictif'}), patch.object(subprocess, 'run', spy):
            tender_pdf.pages(pdf(PAGES))
        self.assertLessEqual(set(seen), {'PATH', 'PYTHONPATH', 'PYTHONDONTWRITEBYTECODE'})


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.api = BusinessServer(self)
        self.tender = self.api.ok('POST', '/api/admin/tenders', dict(title='SI fictif', client='Ministère fictif', reference='DAO-2027-04', deadline='2027-03-20',
                                  owner='', notes='', currency='EUR', budget='', stage='PREPARATION'), status=201)['id']
        self.path = f'/api/admin/tenders/{self.tender}/requirements'

    def send(self, data, status=200):
        return self.api.ok('POST', self.path + '/extract', {'pdf': base64.b64encode(data).decode()}, status=status)

    def test_proposals_cite_their_page_and_nothing_else_is_kept(self):
        result = self.send(pdf(PAGES))
        self.assertEqual([(x['label'], x['page']) for x in result['proposals']],
                         [('Attestation fiscale en cours de validité', 2), ('Copie du RCCM', 2), ('Le soumissionnaire doit proposer un hébergement situé en Guinée', 4)])
        self.assertEqual((result['pages'], result['empty_pages'], result['truncated'], result['stored']), (4, [3], False, False))
        self.assertEqual(len(result['inconsistencies']), 1)
        with self.api.db() as db:
            self.assertNotIn('hébergement situé', '\n'.join(db.iterdump()))
        self.api.ok('POST', self.path, {'items': result['proposals'][:1]}, status=201)
        self.api.ok('POST', self.path, {'items': [dict(label='Saisie à la main', category='PIECE', mandatory=True)]}, status=201)
        self.assertEqual({x['label']: x['page'] for x in self.api.ok('GET', self.path)['items']}, {'Attestation fiscale en cours de validité': 2, 'Saisie à la main': None})

    def test_refusals(self):
        self.assertIn('PDF', self.send(b'PK\x03\x04', 422)['error'])
        self.assertIn('5 Mio', self.send(b'%PDF-' + b'0' * tender_pdf.MAX_BYTES, 422)['error'])
        self.api.ok('POST', self.path + '/extract', {'pdf': '***'}, status=400)
        self.api.ok('POST', self.path + '/extract', {'pdf': 'JVBERi0=', 'text': 'x'}, status=400)
        for page in (0, 301, '2', True):
            self.api.ok('POST', self.path, {'items': [dict(label='abc', category='PIECE', mandatory=True, page=page)]}, status=400)

    def test_no_antivirus_no_reading(self):
        for error, status in ((antivirus.Infected, 422), (antivirus.Unavailable, 503)):
            with self.subTest(status=status), patch.object(antivirus, 'scan', side_effect=error), patch.object(tender_pdf, 'pages') as reader:
                self.send(pdf(PAGES), status)
                reader.assert_not_called()


if __name__ == '__main__':
    unittest.main()
