"""Offline, synthetic secrets only; no application startup."""
import hashlib
import json
from pathlib import Path
import unittest

import business_prod_review as review
import prod_config
from test_prod_compose import IMAGE, fixture
from test_prod_config import environment

ROOT = Path(__file__).resolve().parent


class BusinessProdReviewTests(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / 'server.py').read_bytes()
        compose = fixture()
        compose['services']['app']['environment'] = environment('PROD', prod_config.ORIGIN)
        compose['services']['app']['environment']['DSIG_MFA_REQUIRED_ROLES'] = (
            'ADMIN,CLIENT,DIRECTION,CONTROLE,COMPTABLE,AUDITEUR')
        self.request = {
            'expected_server_sha256': hashlib.sha256(self.source).hexdigest(),
            'expected_image': IMAGE, 'expected_port': 8320, 'compose': compose,
            'rec': environment('REC', 'https://rec.dsig-consulting.com'),
            'candidate': environment('REC', 'https://candidate.invalid'),
        }

    def check(self, status='FAIL', source=None):
        report = review.evaluate(self.request, self.source if source is None else source)
        self.assertEqual(report['status'], status)
        self.assertFalse(report['production_authorized'])
        self.assertFalse(report['production_startup_exercised'])
        self.assertFalse(report['deployment_executed'])
        encoded = json.dumps(report)
        for env in (self.request['compose']['services']['app']['environment'],
                    self.request['rec'], self.request['candidate']):
            for key in prod_config.SECRET_NAMES:
                if env.get(key):
                    self.assertNotIn(env[key], encoded)
        return report

    def test_exact_repository_source_and_synthetic_topology(self):
        self.check('PASS')

    def test_source_reference_mismatch(self):
        report = self.check(source=self.source + b'\n')
        self.assertEqual(report['checks']['source_identity'], 'FAIL')

    def test_guard_prefix_mutations_rejected_even_with_matching_fingerprint(self):
        for mutation in (
            self.source.replace(b"mode = os.environ.get('DSIG_ENV', 'REC')",
                                b"connect()\n    mode = os.environ.get('DSIG_ENV', 'REC')", 1),
            self.source.replace(b"if mode not in ('DEV', 'REC'):",
                                b"if mode not in ('DEV', 'REC', 'PROD'):", 1),
            self.source.replace(b'args = parser.parse_args()', b'args = configure()', 1),
            self.source.replace(b'type=int, default=8080', b'type=int, default=connect()', 1),
        ):
            with self.subTest():
                self.assertNotEqual(mutation, self.source)
                self.request['expected_server_sha256'] = hashlib.sha256(mutation).hexdigest()
                self.assertEqual(self.check(source=mutation)['checks']['early_lock_shape'], 'FAIL')

    def test_compose_entrypoint_unlock_is_rejected(self):
        self.request['compose']['services']['app']['entrypoint'] = ['python', 'server.py']
        self.assertEqual(self.check()['checks']['review_topology'], 'FAIL')

    def test_cross_environment_secrets_fail(self):
        self.request['compose']['services']['app']['environment']['DSIG_MFA_KEY'] = (
            self.request['rec']['DSIG_MFA_KEY'])
        self.assertEqual(self.check()['checks']['configuration_separation'], 'FAIL')

    def test_malformed_input_and_duplicate_fields(self):
        self.assertEqual(review.evaluate({}, self.source)['status'], 'FAIL')
        with self.assertRaises(ValueError):
            json.loads('{"x":1,"x":2}', object_pairs_hook=review.unique_object)
