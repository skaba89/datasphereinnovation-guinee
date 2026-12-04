import json
import unittest
from unittest.mock import patch
from cryptography.fernet import Fernet
from rec_config_revision import plan, rollback_key_compatible
from rec_registry_reader import sha

class ConfigRevisionTests(unittest.TestCase):
    def setUp(self):
        self.old = Fernet.generate_key().decode()
        self.new = Fernet.generate_key().decode()
        self.manifest = dict(release_id='a'*40, image_id='sha256:'+'b'*64)
    def config(self, key, image='image', volume='data'):
        return json.dumps(dict(services=dict(dsig=dict(image=image, volume=volume,
            environment=dict(DSIG_BACKUP_KEY=key, DSIG_ENV='REC'))))).encode()
    def check(self, a, b, **overrides):
        args = dict(installed_raw=a, generation=2, expected_source_sha256=sha(a),
                    expected_target_sha256=sha(b))
        args.update(overrides)
        with patch('rec_config_revision.manifest_config'):
            return plan(self.manifest,a,b,**args)
    def test_exact_rotation_and_no_secret_output(self):
        a,b=self.config(self.old),self.config(self.new)
        r=self.check(a,b)
        self.assertEqual(r['status'],'PASS')
        self.assertNotIn(self.old,str(r))
        self.assertNotIn(self.new,str(r))
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['historical_key_rollback_allowed'])
        self.assertEqual(r,self.check(a,b))
        self.assertNotEqual(r['revision_id'],self.check(a,b,generation=3)['revision_id'])
    def test_refuse_other_changes(self):
        a=self.config(self.old)
        for b in (self.config(self.new,image='other'),self.config(self.new,volume='other'),
                  self.config(self.old),self.config('invalid')):
            self.assertEqual(self.check(a,b)['status'],'BLOCKED')
        self.assertEqual(self.check(a,self.config(self.new),generation=True)['status'],'BLOCKED')
        self.assertEqual(self.check(a,self.config(self.new),installed_raw=b'{}')['status'],'BLOCKED')
    def test_rollback_keeps_new_key(self):
        current=self.config(self.new)
        self.assertFalse(rollback_key_compatible(current,self.config(self.old,image='older')))
        self.assertTrue(rollback_key_compatible(current,self.config(self.new,image='older')))
        self.assertFalse(rollback_key_compatible(current,b'{}'))

    def test_oversized_and_nonbytes_configs_refused(self):
        from rec_registry_reader import LIMIT
        a,b=self.config(self.old),self.config(self.new)
        for raw in (bytearray(b), b' '* (LIMIT+1), b''):
            with self.subTest(kind=type(raw).__name__,size=len(raw)):
                self.assertEqual(self.check(a,raw)['status'],'BLOCKED')
                self.assertFalse(rollback_key_compatible(a,raw))
        self.assertEqual(self.check(a,b,installed_raw=bytearray(a))['status'],'BLOCKED')
