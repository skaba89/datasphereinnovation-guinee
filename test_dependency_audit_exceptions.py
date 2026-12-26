"""Reviewed pip-audit exceptions: exact package and version, short end date, nothing else forgiven."""
import importlib.util
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location('dependency_audit', ROOT / 'scripts' / 'dependency-audit.py')
audit_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit_module)
COMMIT = 'a' * 40
FILES = {p for paths in audit_module.COVERAGE.values() for p in paths}
VULN = 'GHSA-rr9w-vmjp-9cg9'
REASON = 'Aucune version corrigée publiée ; la fonction touchée n’est pas utilisée par DSIG.'


def invoker(rows, code):
    def invoke(*args):
        if args == ('--version',):
            return SimpleNamespace(stdout='pip-audit 2.9.0', returncode=0)
        return SimpleNamespace(stdout=json.dumps({'dependencies': rows}), returncode=code)
    return invoke


def pillow(version='13.0.0', vulns=(VULN,)):
    return [dict(name='cryptography', version='50.0.0', vulns=[]),
            dict(name='pillow', version=version, vulns=[dict(id=v) for v in vulns])]


class ExceptionTest(unittest.TestCase):
    def run_audit(self, rows, code, allowed):
        return audit_module.audit(COMMIT, invoke=invoker(rows, code), files=lambda: FILES, python='3.12.1',
                                  allowed=allowed)

    def test_excused_advisory_passes(self):
        report = self.run_audit(pillow(), 1, {('pillow', '13.0.0'): {VULN}})
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual(report['vulnerabilities'], 0)

    def test_without_exception_it_still_fails(self):
        report = self.run_audit(pillow(), 1, {})
        self.assertEqual((report['status'], report['vulnerabilities']), ('FAIL', 1))

    def test_exception_does_not_follow_another_version(self):
        report = self.run_audit(pillow('12.9.0'), 1, {('pillow', '13.0.0'): {VULN}})
        self.assertEqual(report['status'], 'FAIL')

    def test_other_advisory_on_same_package_still_fails(self):
        report = self.run_audit(pillow(vulns=(VULN, 'GHSA-2222-3333-4444')), 1, {('pillow', '13.0.0'): {VULN}})
        self.assertEqual((report['status'], report['vulnerabilities']), ('FAIL', 1))

    def test_skipped_dependency_is_not_forgiven(self):
        rows = pillow() + [dict(name='private', skip_reason='not on PyPI', vulns=[])]
        report = self.run_audit(rows, 1, {('pillow', '13.0.0'): {VULN}})
        self.assertEqual(report['status'], 'FAIL')

    def test_other_tool_error_is_not_forgiven(self):
        report = self.run_audit(pillow(vulns=()), 2, {('pillow', '13.0.0'): {VULN}})
        self.assertEqual(report['status'], 'FAIL')


class FileTest(unittest.TestCase):
    def load(self, today, **change):
        item = {**dict(id=VULN, package='pillow', version='13.0.0', expires='2027-01-31', reason=REASON), **change}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'e.json'
            path.write_text(json.dumps(dict(schema_version=1, exceptions=[item])), encoding='utf-8')
            return audit_module.exceptions(today, path)

    def test_active_until_its_end_date(self):
        self.assertEqual(self.load(date(2027, 1, 31)), {('pillow', '13.0.0'): {VULN}})

    def test_expired_exception_no_longer_applies(self):
        self.assertEqual(self.load(date(2027, 2, 1)), {})

    def test_long_exception_is_refused(self):
        with self.assertRaises(ValueError):
            self.load(date(2026, 10, 1))

    def test_invalid_entries_are_refused(self):
        for change in (dict(id='anything'), dict(package='Pillow'), dict(version='13'), dict(reason='ok')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.load(date(2026, 12, 26), **change)

    def test_extra_field_is_refused(self):
        with self.assertRaises(ValueError):
            self.load(date(2026, 12, 26), scope='all')

    def test_repository_file_is_valid_and_bounded(self):
        active = audit_module.exceptions(date(2026, 12, 26))
        self.assertEqual(active, {('pillow', '13.0.0'): {VULN}})


if __name__ == '__main__':
    unittest.main()
