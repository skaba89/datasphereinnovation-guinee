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

    def test_every_other_list_follows_the_same_rule(self):
        s = BusinessServer(self)
        s.chain('a')
        s.ok('POST', '/api/admin/consultants', dict(name='Zoé ÇELIK', email='z@example.invalid', role='Géomètre', skills='Forêt', location='Labé', experience='',
             availability='', notes='', status='DISPONIBLE'), status=201)
        with s.db() as db, db:
            db.execute("UPDATE opportunities SET company='Société Énergie'")
            db.execute("UPDATE organizations SET name='Société Énergie',name_key='société énergie'")
            db.execute("UPDATE quotes SET title='Étude d’ÎLOT'")
            db.execute("UPDATE invoices SET reference='ÉCH-1'")
            db.execute("INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES('r1','Aïssatou','Énergie','a@example.invalid','Candidature spontanée','','Forêt')")
            db.execute("INSERT INTO documents(id,category,entity_id,title,size,sha256,ciphertext,actor) VALUES('d1','CV','x','Pièce signée',1,'0',x'00','t')")
            db.execute("INSERT INTO tenders(id,title,client,reference,deadline,owner,notes,currency,budget) VALUES('t1','Forêt classée','Ministère','AO-1','2099-01-01','','','EUR','')")
        found = {'/api/admin/consultants': ('ZOÉ', 'zoe celik', 'GÉOMÈTRE', 'labe'),
                 '/api/admin/crm/organizations': ('ÉNERGIE', 'energie'),
                 '/api/admin/billing': ('éch-1', 'ech-1', 'ÉTUDE'),
                 '/api/admin/requests': ('AÏSSATOU', 'aissatou', 'ENERGIE'),
                 '/api/admin/recruitment': ('AÏSSATOU', 'foret'),
                 '/api/admin/documents': ('PIÈCE', 'piece SIGNEE'),
                 '/api/admin/tenders': ('FORÊT', 'foret', 'ministere')}
        for path, words in found.items():
            for word, total in [(w, 1) for w in words] + [('absent', 0), ('%', 0), ('_', 0)]:
                with self.subTest(path=path, word=word):
                    data = s.ok('GET', path + '?q=' + quote(word))
                    self.assertEqual((data['total'], len(data['items'])), (total, total))


if __name__ == '__main__':
    unittest.main()
