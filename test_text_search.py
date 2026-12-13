"""The search boxes of CRM, quotes and missions ignore case and accents, capital accented letters included."""
import unittest
from urllib.parse import quote

from test_business_routes import BusinessServer


class AccentedSearchTests(unittest.TestCase):
    def test_case_and_accents_never_hide_a_record(self):
        s = BusinessServer(self)
        s.chain('a')
        member = s.ok('POST', '/api/admin/consultants', dict(name='Zoé ÇELIK', email='z@example.invalid', role='R', skills='Forêt', location='', experience='',
                      availability='', notes='', status='DISPONIBLE'), status=201)['id']
        with s.db() as db, db:
            db.execute("UPDATE opportunities SET company='Société Énergie',skills='Géologie'")
            db.execute("UPDATE quotes SET title='Étude d’ÎLOT'")
            db.execute('INSERT INTO mission_members SELECT id,? FROM missions', (member,))
        found = {'/api/admin/crm': ('énergie', 'ÉNERGIE', 'energie', 'SOCIÉTÉ  éner', 'GÉOLOGIE'),
                 '/api/admin/quotes': ('étude', 'ÉTUDE', 'ilot', 'SOCIÉTÉ', 'accepte', 'eur'),
                 '/api/admin/missions': ('ÉTUDE', 'énergie', 'çelik', 'ZOE', 'active')}
        for path, words in found.items():
            for word, total in [(w, 1) for w in words] + [('', 1), ('absent', 0), ('%', 0), ('_', 0), ("'", 0)]:
                with self.subTest(path=path, word=word):
                    data = s.ok('GET', path + '?q=' + quote(word))
                    self.assertEqual((data['total'], len(data['items'])), (total, total))


if __name__ == '__main__':
    unittest.main()
