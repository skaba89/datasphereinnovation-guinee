"""Additional independent tests for the pure REC key revision planner."""
import json
import unittest
from unittest.mock import patch
from cryptography.fernet import Fernet
from rec_config_revision import plan, rollback_key_compatible
from rec_registry_reader import sha


class RotationBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.old = Fernet.generate_key().decode()
        self.new = Fernet.generate_key().decode()
        self.manifest = dict(release_id='a'*40, image_id='sha256:'+'b'*64)

    def raw(self, key, environment='REC'):
        return json.dumps({'services': {'dsig': {'image': 'image', 'environment':
            {'DSIG_BACKUP_KEY': key, 'DSIG_ENV': environment}}}}).encode()

    def check(self, a, b, **kwargs):
        params = dict(installed_raw=a, generation=2, expected_source_sha256=sha(a),
                      expected_target_sha256=sha(b))
        params.update(kwargs)
        with patch('rec_config_revision.manifest_config'):
            return plan(self.manifest, a, b, **params)

    def test_invalid_generation_and_hashes(self):
        a, b = self.raw(self.old), self.raw(self.new)
        for override in ({'generation': 0}, {'generation': 2**31},
                         {'generation': '2'}, {'expected_source_sha256': '0'*64},
                         {'expected_target_sha256': '0'*64}):
            with self.subTest(override=override):
                result = self.check(a, b, **override)
                self.assertEqual(result['status'], 'BLOCKED')
                self.assertFalse(result['operational_permit'])
                self.assertFalse(result['production_authorized'])

    def test_environment_change_refused(self):
        self.assertEqual(self.check(self.raw(self.old), self.raw(self.new, 'PROD'))['status'], 'BLOCKED')

    def test_invalid_config_cannot_authorize_rollback(self):
        for raw in (b'null', b'[]', b'{}', b'not-json', self.raw('invalid')):
            with self.subTest(raw=raw):
                self.assertFalse(rollback_key_compatible(self.raw(self.new), raw))
