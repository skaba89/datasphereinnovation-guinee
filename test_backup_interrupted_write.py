"""Synthetic fault injection; no live archives or configuration."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import operations


class InterruptedWriteTests(unittest.TestCase):
    def test_failed_fsync_removes_incomplete_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'candidate.dsigbak'
            with patch('operations.os.fsync', side_effect=OSError('synthetic disk failure')):
                with self.assertRaises(OSError):
                    operations.write_new(target, b'synthetic')
            self.assertFalse(target.exists())

    def test_directory_sync_failure_removes_candidate_only(self):
        with tempfile.TemporaryDirectory() as folder:
            previous = Path(folder) / 'historical.dsigbak'
            previous.write_bytes(b'historical')
            target = Path(folder) / 'candidate.dsigbak'
            with patch('operations.sync_directory', side_effect=OSError('synthetic sync failure')):
                with self.assertRaises(OSError):
                    operations.write_new(target, b'candidate')
            self.assertFalse(target.exists())
            self.assertEqual(previous.read_bytes(), b'historical')

    def test_existing_archive_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'historical.dsigbak'
            operations.write_new(target, b'historical')
            with self.assertRaises(FileExistsError):
                operations.write_new(target, b'candidate')
            self.assertEqual(target.read_bytes(), b'historical')
