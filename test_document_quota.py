"""Document vault ceiling (A2): configurable within what one encrypted backup can hold, visible before it is reached."""
import base64
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import documents
import operations
from test_business_routes import BusinessServer

ROUTE = '/api/admin/documents'
MIB = 1024 * 1024


def pdf(size, mark=b'x'):
    return base64.b64encode(b'%PDF-1.4\n' + mark * (size - 15) + b'\n%%EOF').decode()


class DocumentQuotaTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.a, self.b = self.s.chain('a'), self.s.chain('b')
        for change in (patch.dict(os.environ, {'DSIG_DOCUMENT_MAX_MIB': '', 'DSIG_DOCUMENT_ORG_MAX_MIB': ''}),):
            change.start()
            self.addCleanup(change.stop)

    def limit(self, **values):
        change = patch.dict(os.environ, values)
        change.start()
        self.addCleanup(change.stop)

    def upload(self, entity, mark, status=201, category='CONTRAT', size=700 * 1024):
        return self.s.ok('POST', ROUTE, dict(category=category, entity_id=entity, title='T', content=pdf(size, mark)), status=status)

    def usage(self):
        return self.s.ok('GET', ROUTE)['usage']

    def test_default_is_unchanged_and_usage_is_shown(self):
        usage = self.usage()
        self.assertEqual((usage['limit'], usage['organization_limit'], usage['warning'], usage['organizations']), (20 * MIB, None, False, []))
        self.assertGreater(usage['used'], 0)

    def test_total_limit_follows_configuration(self):
        self.limit(DSIG_DOCUMENT_MAX_MIB='1')
        self.upload(self.a['mission'], b'1')
        error = self.upload(self.b['mission'], b'2', 409)['error']
        self.assertIn('1 Mio', error)
        self.assertIn('exploitation', error)
        self.limit(DSIG_DOCUMENT_MAX_MIB='2')
        self.upload(self.b['mission'], b'2')

    def test_warning_before_saturation(self):
        self.limit(DSIG_DOCUMENT_MAX_MIB='1')
        self.assertFalse(self.usage()['warning'])
        self.upload(self.a['mission'], b'1', size=900 * 1024)
        self.assertTrue(self.usage()['warning'])

    def test_organization_limit(self):
        self.limit(DSIG_DOCUMENT_ORG_MAX_MIB='1')
        self.upload(self.a['mission'], b'1')
        self.assertIn('Org a', self.upload(self.a['quote'], b'2', 409, 'DEVIS')['error'])
        self.upload(self.b['mission'], b'2')
        # A CV belongs to no client organisation: only the total applies.
        self.upload(self.a['consultant'], b'3', category='CV')
        usage = self.usage()
        self.assertEqual(usage['organization_limit'], MIB)
        self.assertEqual({x['name']: x['warning'] for x in usage['organizations']}, {'Org a': False, 'Org b': False})

    def test_only_safe_values_start_the_server(self):
        for name, value in (('DSIG_DOCUMENT_MAX_MIB', '0'), ('DSIG_DOCUMENT_MAX_MIB', '33'), ('DSIG_DOCUMENT_MAX_MIB', '20.5'), ('DSIG_DOCUMENT_MAX_MIB', 'x'),
                            ('DSIG_DOCUMENT_ORG_MAX_MIB', '21'), ('DSIG_DOCUMENT_ORG_MAX_MIB', '-1')):
            with self.subTest(name=name, value=value), tempfile.TemporaryDirectory() as tmp:
                env = {k: v for k, v in os.environ.items() if not k.startswith('DSIG_')} | {
                    'DSIG_ENV': 'REC', 'DSIG_DB': str(Path(tmp) / 'db.sqlite3'), name: value}
                run = subprocess.run([sys.executable, 'server.py', '--port', '0'], env=env, capture_output=True, text=True, timeout=30,
                                     cwd=Path(__file__).resolve().parent)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(name, run.stderr)
                self.assertFalse((Path(tmp) / 'db.sqlite3').exists())

    def test_highest_limit_still_fits_one_encrypted_backup(self):
        """Documents are stored as Fernet text (4/3): a full vault must leave a third of the backup size to business data."""
        self.assertLessEqual(documents.MAX_CONFIGURABLE * MIB * 4 / 3, operations.MAX_DB_BYTES * 2 / 3 + 1)


if __name__ == '__main__':
    unittest.main()
