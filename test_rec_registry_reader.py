import json
import os
import tempfile
import unittest
from pathlib import Path

from rec_registry_reader import Registry, sha
import test_rec_promotion_plan as fixtures
from test_rec_promotion_plan import raw


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.PromotionPlanTests()
        self.fixture.setUp()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        self.pointer = dict(schema_version=1,active_release=self.fixture.a,previous_release=None,
                            environment='REC',production_authorized=False)
        self.write(self.root/'active.json',raw(self.pointer))
        for manifest, config in ((self.fixture.active,self.fixture.before),
                                 (self.fixture.candidate,self.fixture.after)):
            directory = self.root/manifest['release_id']
            directory.mkdir(mode=0o700)
            m = raw(manifest)
            self.write(directory/'manifest.json',m)
            self.write(directory/'compose.approved.json',config)
            self.write(directory/'SHA256SUMS',(sha(config)+'  compose.approved.json\n'+sha(m)+'  manifest.json\n').encode())

    def write(self,path,data):
        path.write_bytes(data)
        path.chmod(0o600)

    def registry(self):
        return Registry(self.root,owner=os.getuid())

    def test_inventory(self):
        with self.registry() as registry:
            entries = registry.inventory()
        self.assertEqual(len(entries),2)
        self.assertEqual(sum(item['active'] for item in entries),1)

    def test_simulation(self):
        f = self.fixture
        with self.registry() as registry:
            result = registry.simulate(f.b,raw(f.local),raw(f.ci),f.report)
        self.assertEqual(result['status'],'PASS')
        self.assertFalse(result['activation_executed'])

    def test_invalid_revision(self):
        with self.registry() as registry:
            with self.assertRaises(ValueError):
                registry.release('../active.json')

    def test_bad_permissions(self):
        (self.root/'active.json').chmod(0o644)
        with self.registry() as registry:
            with self.assertRaises(ValueError):
                registry.active()

    def test_symlink(self):
        target = self.root/'active.json'
        target.rename(self.root/'saved.json')
        target.symlink_to('saved.json')
        with self.registry() as registry:
            with self.assertRaises(OSError):
                registry.active()

    def test_checksum_tampering(self):
        self.write(self.root/self.fixture.b/'SHA256SUMS',b'bad')
        with self.registry() as registry:
            with self.assertRaises(ValueError):
                registry.inventory()

    def test_duplicate_key(self):
        self.write(self.root/'active.json',b'{"schema_version":1,"schema_version":1}')
        with self.registry() as registry:
            with self.assertRaises(ValueError):
                registry.active()

    def test_unknown_active(self):
        self.pointer['active_release']='f'*40
        self.write(self.root/'active.json',raw(self.pointer))
        with self.registry() as registry:
            with self.assertRaises(ValueError):
                registry.inventory()

    def test_hardlink(self):
        os.link(self.root/'active.json',self.root/'copy')
        with self.registry() as registry:
            with self.assertRaises(ValueError):
                registry.active()
