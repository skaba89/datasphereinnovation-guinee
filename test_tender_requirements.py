"""Requirement extraction, compliance matrix, human validation and submission guard."""
import unittest

import tender_requirements
from test_business_routes import ZERO, BusinessServer

TEXT = """RÈGLEMENT DE LA CONSULTATION DAO-2027-04
La présente consultation porte sur un système d’information.
Date limite de remise des offres : 15 mars 2027 à 10 h.
Pièces à fournir :
- Attestation fiscale en cours de validité
- Copie du RCCM ;
1. Trois références similaires
Le soumissionnaire doit proposer un hébergement en Guinée. Une démonstration est souhaitée.
Le budget est exprimé en euros.
Documents souhaités :
* Plaquette commerciale
"""


class ExtractionTests(unittest.TestCase):
    def test_sentences_lists_and_optional_items(self):
        found = [(x['label'], x['category'], x['mandatory']) for x in tender_requirements.extract(TEXT)]
        self.assertEqual(found, [
            ('Attestation fiscale en cours de validité', 'PIECE', True),
            ('Copie du RCCM', 'PIECE', True),
            ('Trois références similaires', 'PIECE', True),
            ('Le soumissionnaire doit proposer un hébergement en Guinée', 'TECHNIQUE', True),
            ('Une démonstration est souhaitée', 'TECHNIQUE', False),
            ('Plaquette commerciale', 'TECHNIQUE', False)])

    def test_neutral_text_repeated_lines_and_limit(self):
        self.assertEqual(tender_requirements.extract('Présentation du ministère.\nContexte du projet.'), [])
        self.assertEqual(len(tender_requirements.extract('Le candidat doit signer.\nLE CANDIDAT DOIT SIGNER')), 1)
        self.assertEqual(len(tender_requirements.extract('\n'.join(f'Le candidat doit fournir la pièce {n}' for n in range(500)))), 200)

    def test_inconsistencies(self):
        tender = dict(reference='DAO-2027-04', deadline='2027-03-15', currency='EUR', budget='1000')
        self.assertEqual(tender_requirements.inconsistencies(TEXT, tender), [])
        found = tender_requirements.inconsistencies(TEXT, dict(reference='AUTRE-1', deadline='2027-03-20', currency='GNF', budget='1000'))
        self.assertEqual(len(found), 3)
        self.assertIn('2027-03-15', found[0])
        # Other dates and impossible dates are not submission deadlines.
        self.assertEqual(tender_requirements.inconsistencies('Publié le 01/02/2027.\nDate limite : 45/13/2027', {**tender, 'reference': ''}), [])


class MatrixTests(unittest.TestCase):
    def setUp(self):
        self.api = BusinessServer(self)
        self.fields = dict(title='SI fictif', client='Ministère fictif', reference='DAO-2027-04', deadline='2027-03-20', owner='',
                           notes='', currency='EUR', budget='1000', stage='PREPARATION')
        self.tender = self.api.ok('POST', '/api/admin/tenders', self.fields, status=201)['id']
        self.path = f'/api/admin/tenders/{self.tender}/requirements'

    def matrix(self):
        return self.api.ok('GET', self.path)

    def add(self, *labels, mandatory=True, status=201):
        return self.api.ok('POST', self.path, {'items': [dict(label=x, category='PIECE', mandatory=mandatory) for x in labels]}, status=status)

    def review(self, item, state, evidence='Pièce vérifiée', status=200):
        return self.api.ok('PATCH', '/api/admin/tenders/requirements/' + item['id'],
                           dict(version=item['version'], status=state, evidence=evidence), status=status)

    def test_text_is_analysed_but_never_stored(self):
        result = self.api.ok('POST', self.path + '/extract', {'text': TEXT})
        self.assertEqual(len(result['proposals']), 6)
        self.assertEqual(len(result['inconsistencies']), 1)
        self.assertEqual((result['ai_generated'], result['stored']), (False, False))
        self.assertEqual(self.matrix()['items'], [])
        with self.api.db() as db:
            self.assertNotIn('hébergement en Guinée', '\n'.join(db.iterdump()))

    def test_human_review_drives_the_summary(self):
        self.assertEqual(self.add('Attestation fiscale', 'RCCM'), {'added': 2})
        self.assertEqual(self.add('attestation FISCALE', 'Plaquette', mandatory=False), {'added': 1})
        first, second, _ = self.matrix()['items']
        self.review(first, 'CONFORME', evidence='  ', status=400)
        self.review(first, 'CONFORME')
        self.review(first, 'PARTIEL', status=409)
        self.review(second, 'NON_CONFORME', evidence='Document expiré')
        data = self.matrix()
        self.assertEqual(data['summary'], {'total': 3, 'mandatory': 2, 'to_review': 0, 'compliant': 1,
                                           'missing_documents': [second['label']], 'blocking': [second['label']]})
        self.assertTrue(data['items'][0]['reviewer'])
        with self.api.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM tender_requirement_events').fetchone()[0], 2)

    def test_submission_waits_for_the_review_of_mandatory_items(self):
        path = '/api/admin/tenders/' + self.tender
        self.add('Attestation fiscale')
        self.add('Plaquette', mandatory=False)
        refused = self.api.ok('PATCH', path, {**self.fields, 'stage': 'DEPOSE', 'version': 1}, status=409)
        self.assertIn('1 exigence(s)', refused['error'])
        self.review(self.matrix()['items'][0], 'PARTIEL')
        self.api.ok('PATCH', path, {**self.fields, 'stage': 'DEPOSE', 'version': 1})

    def test_invalid_input(self):
        for body in ({}, {'items': []}, {'items': [{'label': 'ab', 'category': 'PIECE', 'mandatory': True}]},
                     {'items': [{'label': 'abc', 'category': 'X', 'mandatory': True}]},
                     {'items': [{'label': 'abc', 'category': 'PIECE', 'mandatory': 1}]}):
            with self.subTest(body=body):
                self.api.ok('POST', self.path, body, status=400)
        for text in ('', ' ', 'a' * 100_001, 3):
            self.api.ok('POST', self.path + '/extract', {'text': text}, status=400)
        missing = f'/api/admin/tenders/{ZERO}/requirements'
        self.api.ok('GET', missing, status=404)
        self.api.ok('POST', missing, {'items': [dict(label='abc', category='PIECE', mandatory=True)]}, status=404)
        self.api.ok('PATCH', '/api/admin/tenders/requirements/' + ZERO, dict(version=1, status='CONFORME', evidence='E'), status=404)


if __name__ == '__main__':
    unittest.main()
