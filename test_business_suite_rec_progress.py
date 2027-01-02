"""Uses the real gate constants, digest and decision function with fictitious reports."""
import copy
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('rec_progress', Path(__file__).with_name('scripts') /
                                              'business-suite-rec-progress.py')
progress = importlib.util.module_from_spec(spec)
spec.loader.exec_module(progress)
gate = progress.gate

COMMIT = 'a' * 40
IMAGE = 'sha256:' + 'b' * 64


def rehash(report):
    report['report_sha256'] = gate.sha(gate.canonical({k: v for k, v in report.items() if k != 'report_sha256'}))
    return report


def fixture(missing=True):
    controls = {name: {'status': 'PASS', 'reason': None, 'facts': {'synthetic': True}}
                for name in gate.CONTROLS}
    if missing:
        controls['supervision'] = {'status': 'MISSING', 'reason': 'private detail',
                                   'facts': {'never_output': 'private path'}}
    return rehash({'schema_version': 1, 'scope': 'rec_release_gate', 'git_commit': COMMIT,
                   'image_id': IMAGE, 'generated_at': '2000-01-01T00:00:00Z',
                   'ci_provenance': 'github_api_live', 'controls': controls,
                   'decision': gate.decide(controls), 'passed': len(gate.CONTROLS) - int(missing),
                   'total': len(gate.CONTROLS), **dict.fromkeys(progress.AUTHORIZATION_FLAGS, False)})


class RecProgressTests(unittest.TestCase):
    def test_existing_gate_blocked_report_is_redacted(self):
        result = progress.summarize(fixture(), COMMIT, IMAGE)
        self.assertEqual(result['reported_decision'], 'BLOCKED')
        self.assertEqual(result['pending_controls'], ['supervision'])
        self.assertEqual(result['total'], len(gate.CONTROLS))
        self.assertNotIn('private', str(result))
        self.assertNotIn(COMMIT, str(result))

    def test_even_reported_go_is_not_authorization(self):
        result = progress.summarize(fixture(False), COMMIT, IMAGE)
        self.assertEqual(result['reported_decision'], 'GO')
        self.assertTrue(result['reevaluate_required'])
        self.assertFalse(result['source_authenticated'])
        self.assertFalse(result['freshness_verified'])
        self.assertTrue(all(result[flag] is False for flag in progress.AUTHORIZATION_FLAGS))

    def test_controls_cannot_be_omitted(self):
        report = fixture()
        del report['controls']['remote_backup']
        with self.assertRaisesRegex(ValueError, 'control_set_mismatch'):
            progress.summarize(rehash(report), COMMIT, IMAGE)

    def test_tampering_or_wrong_candidate(self):
        report = fixture()
        report['passed'] = 1
        with self.assertRaisesRegex(ValueError, 'report_digest_mismatch'):
            progress.summarize(report, COMMIT, IMAGE)
        with self.assertRaisesRegex(ValueError, 'count_mismatch'):
            progress.summarize(rehash(report), COMMIT, IMAGE)
        with self.assertRaisesRegex(ValueError, 'candidate_mismatch'):
            progress.summarize(fixture(), 'c' * 40, IMAGE)

    def test_offline_ci_cannot_pass_and_no_bypass(self):
        for key, value in (('ci_provenance', 'offline_unauthenticated'),
                           ('production_authorized', True), ('decision', 'GO')):
            with self.subTest(key=key):
                report = copy.deepcopy(fixture())
                report[key] = value
                with self.assertRaises(ValueError):
                    progress.summarize(rehash(report), COMMIT, IMAGE)


if __name__ == '__main__':
    unittest.main()
