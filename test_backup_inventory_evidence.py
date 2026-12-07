import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("inventory", Path(__file__).parent / "scripts/backup-inventory-evidence.py")
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)

@unittest.skipIf(os.name == "nt", "POSIX permissions required")
class BackupInventoryTests(unittest.TestCase):
    def test_metadata_and_freshness(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            directory.chmod(0o700)
            self.assertEqual(inventory.inspect(directory)["status"], "FAIL")
            archive = directory / "dsig-rec-test.dsigbak"
            archive.write_bytes(b"synthetic")
            archive.chmod(0o600)
            now = time.time()
            report = inventory.inspect(directory, now)
            self.assertEqual(report["status"], "PASS")
            self.assertFalse(report["restoration_verified"])
            self.assertFalse(report["production_authorized"])
            self.assertEqual(inventory.inspect(directory, now + 27*3600)["status"], "FAIL")
            archive.chmod(0o644)
            self.assertEqual(inventory.inspect(directory, now)["status"], "FAIL")
            archive.chmod(0o600)
            (directory / "dsig-rec-link.dsigbak").symlink_to(archive)
            self.assertEqual(inventory.inspect(directory, now)["status"], "FAIL")
            self.assertEqual(archive.read_bytes(), b"synthetic")
