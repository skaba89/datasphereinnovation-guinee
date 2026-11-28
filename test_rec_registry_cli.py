import os
import unittest
from pathlib import Path
from unittest.mock import patch

import test_rec_registry_reader as fixtures
from test_rec_promotion_plan import raw
from rec_registry_cli import run, exclusive_lock, main


class CliTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.RegistryTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.lockdir = self.root.parent / (self.root.name + '-lock')
        self.lockdir.mkdir(mode=0o700)
        self.addCleanup(self.lockdir.rmdir)
        self.lock = self.lockdir / 'global.lock'
        self.lock.touch(mode=0o600)
        self.addCleanup(self.lock.unlink)
        self.evidence = self.root.parent / (self.root.name + '-evidence')
        self.evidence.mkdir(mode=0o700)
        self.addCleanup(self.evidence.rmdir)
        f = self.fixture.fixture
        target = self.evidence / f.b
        target.mkdir(mode=0o700)
        self.addCleanup(target.rmdir)
        for name, value in [('qualification-consolidated.json', f.local),
                            ('ci-proof.json', f.ci), ('image-verification.json', f.report)]:
            path = target / name
            self.fixture.write(path, raw(value))
            self.addCleanup(path.unlink)

    def execute(self, action, target=None):
        result = run(action,target,registry=self.root,lock=self.lock,
                     evidence_root=self.evidence,owner=os.getuid())
        for flag in ('activation_authorized','activation_executed','startup_authorized','production_authorized','live_state_verified'):
            self.assertIs(result[flag],False)
        return result

    def test_inventory(self):
        self.assertEqual(len(self.execute('releases')['releases']),2)

    def test_status(self):
        self.assertEqual(self.execute('status')['active']['release_id'],self.fixture.fixture.a)

    def test_audit(self):
        self.assertEqual(self.execute('audit')['registered_releases'],2)

    def test_qualify_and_promote_simulate(self):
        for action in ('qualify','promote'):
            self.assertEqual(self.execute(action,self.fixture.fixture.b)['status'],'PASS')

    def test_rollback_blocked(self):
        self.assertEqual(self.execute('rollback')['status'],'BLOCKED')

    def test_lock_contention(self):
        with exclusive_lock(self.lock,os.getuid()):
            self.assertEqual(self.execute('audit')['reason'],'deployment_lock_busy')
        self.assertEqual(self.execute('audit')['status'],'PASS')

    def test_bad_lock_mode(self):
        self.lock.chmod(0o644)
        self.assertEqual(self.execute('audit')['status'],'FAIL')

    def test_missing_lock(self):
        self.lock.rename(self.lockdir/'saved')
        try:
            self.assertEqual(self.execute('audit')['status'],'FAIL')
        finally:
            (self.lockdir/'saved').rename(self.lock)

    def test_path_escape(self):
        self.assertEqual(self.execute('promote','../active.json')['status'],'FAIL')

    def test_apply_refused(self):
        with self.assertRaises(SystemExit):
            main(['promote',self.fixture.fixture.b,'--apply'])

    def test_non_root_cli_refused(self):
        with patch('rec_registry_cli.os.geteuid',return_value=10001):
            self.assertEqual(main(['audit']),1)
