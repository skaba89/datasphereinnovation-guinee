import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from rec_config_chain_snapshot import create_snapshot
from rec_config_chain_reader import inspect_chain
from rec_transaction_journal import digest


@unittest.skipUnless(hasattr(os, 'getuid') and hasattr(os, 'O_NOFOLLOW'), 'POSIX private registry')
class ChainSnapshotTests(unittest.TestCase):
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
        self.args = dict(anchor_hash='a'*64, anchor_generation=0, owner=os.getuid())

    def create(self):
        return create_snapshot(self.root, entries=[self.entry], **self.args)

    def test_roundtrip_and_exclusive_publication(self):
        result = self.create()
        self.assertFalse(result['operational_permit'])
        target = self.root/'revisions.json'
        before = target.read_bytes()
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        read = inspect_chain(self.root, expected_revision_id=self.entry['revision_id'],
                             expected_generation=1, **self.args)
        self.assertEqual(read, result)
        with self.assertRaises(FileExistsError):
            self.create()
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [target])

    def test_invalid_chain_not_written(self):
        with self.assertRaises(ValueError):
            create_snapshot(self.root, entries=[], **self.args)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_interrupted_file_sync_not_published(self):
        with patch('rec_config_chain_snapshot.os.fsync', side_effect=OSError('synthetic')):
            with self.assertRaises(OSError):
                self.create()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_unsafe_directory_refused(self):
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):
            self.create()
        self.assertEqual(list(self.root.iterdir()), [])
