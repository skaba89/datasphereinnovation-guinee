import os
import tempfile
import unittest
from pathlib import Path

import test_rec_registry_reader as registry_fixtures
import test_rec_live_preflight as runtime_fixtures
from test_rec_promotion_plan import raw
from rec_dynamic_monitor import sample
from rec_registry_cli import exclusive_lock
from rec_transaction_journal import Journal


class DynamicMonitorTests(unittest.TestCase):
    def setUp(self):
        self.registry=registry_fixtures.RegistryTests()
        self.registry.setUp()
        self.addCleanup(self.registry.doCleanups)
        self.runtime=runtime_fixtures.LivePreflightTests()
        self.runtime.setUp()
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.lock=self.root/'global.lock'
        self.lock.touch(mode=0o600)
        self.config=self.root/'compose.rec.approved.json'
        self.config.write_bytes(self.runtime.raw)
        self.config.chmod(0o600)
        self.journal=self.root/'transactions'
        self.journal.mkdir(mode=0o700)

    def run_sample(self,**options):
        report=sample(registry=self.registry.root,lock=self.lock,canonical_path=self.config,
                      journal_path=self.journal,owner=os.getuid(),invoke=self.runtime.invoke,**options)
        self.assertFalse(report['automatic_remediation'])
        self.assertFalse(report['production_authorized'])
        self.assertFalse(report['activation_executed'])
        return report

    def test_nominal(self):
        report=self.run_sample()
        self.assertEqual(report['status'],'PASS')
        self.assertEqual(report['active_release'],self.registry.fixture.a)
        self.assertEqual(len(report['runtime_checks']),14)

    def test_dynamic_version(self):
        f=self.registry.fixture
        pointer=dict(schema_version=1,active_release=f.b,previous_release=f.a,
                     environment='REC',production_authorized=False)
        self.registry.write(self.registry.root/'active.json',raw(pointer))
        self.config.write_bytes(f.after)
        self.runtime.rec['Image']=f.new
        self.runtime.rec['Config']['Labels']['org.opencontainers.image.revision']=f.b
        report=self.run_sample()
        self.assertEqual(report['status'],'PASS')
        self.assertEqual(report['active_release'],f.b)

    def test_lock_busy(self):
        with exclusive_lock(self.lock,os.getuid()):
            self.assertEqual(self.run_sample()['status'],'DEFERRED')

    def test_drift(self):
        self.runtime.rec['HostConfig']['Privileged']=True
        self.assertEqual(self.run_sample()['status'],'FAIL')

    def test_canonical_mismatch(self):
        self.config.write_bytes(b'{}')
        self.assertFalse(self.run_sample()['checks']['canonical_file'])

    def test_pending_transaction(self):
        f=self.registry.fixture
        with Journal(self.journal,owner=os.getuid()) as log:
            log.prepare(f.a,f.b,'e'*64)
        report=self.run_sample()
        self.assertEqual(report['journal_state'],'PREPARED')
        self.assertEqual(report['status'],'FAIL')

    def test_preparation_only_before_authorization(self):
        f=self.registry.fixture
        with Journal(self.journal,owner=os.getuid()) as log:
            r=log.prepare(f.a,f.b,'e'*64)
            for state in ('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'):
                self.assertEqual(self.run_sample(preparation=True)['status'],
                                 'FAIL' if state=='ACTIVATING' else 'PASS')
                self.assertEqual(self.run_sample()['status'],'FAIL')
                r=log.advance(r['transaction_id'],r['head'],state,'e'*64)
            self.assertEqual(self.run_sample(preparation=True)['status'],'FAIL')

    def test_preparation_of_another_source(self):
        f=self.registry.fixture
        with Journal(self.journal,owner=os.getuid()) as log:
            log.prepare(f.b,f.a,'e'*64)
        self.assertEqual(self.run_sample(preparation=True)['status'],'FAIL')

    def test_preparation_keeps_runtime_checks(self):
        f=self.registry.fixture
        with Journal(self.journal,owner=os.getuid()) as log:
            log.prepare(f.a,f.b,'e'*64)
        self.runtime.rec['HostConfig']['Privileged']=True
        self.assertEqual(self.run_sample(preparation=True)['status'],'FAIL')

    def test_terminal_rehearsal(self):
        f=self.registry.fixture
        with Journal(self.journal,owner=os.getuid()) as log:
            r=log.prepare(f.a,f.b,'e'*64)
            log.advance(r['transaction_id'],r['head'],'ABORTED','e'*64)
        self.assertEqual(self.run_sample()['status'],'PASS')

    def test_missing_journal_directory(self):
        self.journal.rmdir()
        self.assertEqual(self.run_sample()['status'],'FAIL')

    def test_config_permissions(self):
        self.config.chmod(0o644)
        self.assertEqual(self.run_sample()['status'],'FAIL')
