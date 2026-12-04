import json
import os
import tempfile
import unittest
from pathlib import Path
from rec_config_chain_reader import inspect_chain
from rec_transaction_journal import digest


@unittest.skipUnless(hasattr(os, 'getuid') and hasattr(os, 'O_NOFOLLOW'), 'POSIX private registry')
class ChainReaderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.root.chmod(0o700)
        revision = dict(schema_version=1, environment='REC', purpose='backup_key_rotation',
                        release_id='a'*40, image_id='sha256:'+'b'*64,
                        source_config_sha256='a'*64, target_config_sha256='b'*64,
                        key_generation=1, production_authorized=False)
        self.entry = dict(revision_id=digest(revision), revision=revision)
        self.file = self.root/'revisions.json'
        self.file.write_text(json.dumps([self.entry]))
        self.file.chmod(0o600)
        self.args = dict(anchor_hash='a'*64, anchor_generation=0,
                         expected_revision_id=self.entry['revision_id'],
                         expected_generation=1, owner=os.getuid())

    def check(self, **overrides):
        return inspect_chain(self.root, **(self.args | overrides))

    def test_pinned_head_read_only(self):
        before = self.file.read_bytes()
        result = self.check()
        self.assertEqual(result['status'], 'PASS')
        self.assertFalse(result['operational_permit'])
        self.assertEqual(self.file.read_bytes(), before)

    def test_stale_anchor_or_head_refused(self):
        for override in (dict(expected_generation=2), dict(expected_revision_id='f'*64),
                         dict(anchor_hash='f'*64)):
            self.assertEqual(self.check(**override)['status'], 'BLOCKED')

    def test_unsafe_permissions_refused(self):
        self.file.chmod(0o644)
        self.assertEqual(self.check()['status'], 'BLOCKED')

    def test_symlink_refused(self):
        other = self.root/'other.json'
        self.file.rename(other)
        self.file.symlink_to(other)
        self.assertEqual(self.check()['status'], 'BLOCKED')

    def test_invalid_json_refused(self):
        self.file.write_text('[{"revision_id":1,"revision_id":2}]')
        self.assertEqual(self.check()['status'], 'BLOCKED')
