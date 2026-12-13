"""Consolidated CI: every command of the former per-contract CMS workflows still runs, unmasked."""
import re
import unittest
from pathlib import Path

import rec_release_gate

ROOT = Path(__file__).resolve().parent
WORKFLOWS = ROOT / '.github/workflows'
# (step, command): every distinct command of the 35 cms-*.yml files at 9db5e68.
BEFORE = (
    ('cms-account-registry', 'node scripts/test-public-cms-account-registry.mjs'),
    ('cms-article-editor-ui (editor)', 'node --check public-cms-articles/editor.mjs'),
    ('cms-article-editor-ui (article-editor-ui)', 'node scripts/test-public-cms-article-editor-ui.mjs'),
    ('cms-article-index', 'node scripts/test-public-cms-article-index.mjs'),
    ('cms-article-preview', 'node scripts/test-public-cms-article-preview.mjs'),
    ('cms-audit-contract (audit-event)', 'node scripts/test-public-cms-audit-event.mjs'),
    ('cms-audit-contract (audit-checkpoint)', 'node scripts/test-public-cms-audit-checkpoint.mjs'),
    ('cms-audit-contract (audit-store)', 'node scripts/test-public-cms-audit-store.mjs'),
    ('cms-auth-http', 'node scripts/test-public-cms-auth-http.mjs'),
    ('cms-auth-service', 'node scripts/test-public-cms-auth-service.mjs'),
    ('cms-authorized-articles', 'node scripts/test-public-cms-authorized-articles.mjs'),
    ('cms-confirmed-enrollment', 'node scripts/test-public-cms-confirmed-enrollment.mjs'),
    ('cms-csrf', 'node scripts/test-public-cms-csrf.mjs'),
    ('cms-http-security', 'node scripts/test-public-cms-http-security.mjs'),
    ('cms-login-throttle', 'node scripts/test-public-cms-login-throttle.mjs'),
    ('cms-login-ui', 'node scripts/test-public-cms-login-ui.mjs'),
    ('cms-loopback-https', 'node scripts/test-public-cms-loopback-https.mjs'),
    ('cms-mfa-composed', 'node scripts/test-public-cms-mfa-composed.mjs'),
    ('cms-mfa-enrollment', 'node scripts/test-public-cms-mfa-enrollment.mjs'),
    ('cms-mfa-envelope', 'node scripts/test-public-cms-mfa-envelope.mjs'),
    ('cms-mfa-recovery', 'node scripts/test-public-cms-mfa-recovery.mjs'),
    ('cms-mfa-registry', 'node scripts/test-public-cms-mfa-registry.mjs'),
    ('cms-mfa-replay-ledger', 'node scripts/test-public-cms-mfa-replay-ledger.mjs'),
    ('cms-new-article', 'node scripts/test-public-cms-new-article.mjs'),
    ('cms-new-article-export', 'node scripts/test-public-cms-new-article-export.mjs'),
    ('cms-new-article-store', 'node scripts/test-public-cms-new-article-store.mjs'),
    ('cms-official-photo', 'node scripts/test-public-cms-official-photo.mjs'),
    ('cms-password-contract', 'node scripts/test-public-cms-password.mjs'),
    ('cms-photo-integrity', 'node scripts/test-public-cms-photo-integrity.mjs'),
    ('cms-photo-rights-review', 'node scripts/test-public-cms-photo-rights-review.mjs'),
    ('cms-private-auth-runtime', 'node scripts/test-public-cms-private-auth-runtime.mjs'),
    ('cms-real-tls', 'node scripts/test-public-cms-real-tls.mjs'),
    ('cms-recovery-store', 'node scripts/test-public-cms-recovery-store.mjs'),
    ('cms-request-authorization', 'node scripts/test-public-cms-request-authorization.mjs'),
    ('cms-review-audit', 'node scripts/test-public-cms-review-audit.mjs'),
    ('cms-review-store', 'node scripts/test-public-cms-review-store.mjs'),
    ('cms-session-contract', 'node scripts/test-public-cms-session-store.mjs'),
    ('cms-totp', 'node scripts/test-public-cms-totp.mjs'),
)
# Added since: the CMS as a running product (V336).
ADDED = (
    ('cms-article-workspace (syntax)', 'node --check public-cms-articles/workspace.mjs'),
    ('cms-workflow', 'node scripts/test-public-cms-workflow.mjs'),
    ('cms-operational-journey', 'node scripts/test-public-cms-operational.mjs'),
)
CONCURRENCY = ("  group: ${{ github.workflow }}-${{ github.event_name == 'pull_request' && github.ref || github.run_id }}\n"
               "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}\n")
SHELL = 'defaults:\n  run:\n    shell: bash --noprofile --norc -euo pipefail {0}\n'


def read(name):
    return (WORKFLOWS / name).read_text(encoding='utf-8')


class WorkflowTests(unittest.TestCase):
    def test_cms_commands_equivalent(self):
        text = read('cms.yml')
        step = re.compile(r'      - name: (.+)\n        if: \$\{\{ !cancelled\(\) \}\}\n        run: (.+)\n')
        self.assertEqual(tuple(step.findall(text)), BEFORE + ADDED)
        # Nothing but these exact steps follows the marker: no continue-on-error, no other condition.
        self.assertEqual(step.sub('', text.split('fails the job.\n', 1)[1]), '')
        self.assertNotIn('continue-on-error', text)
        self.assertEqual(len(BEFORE + ADDED), len({n for n, _ in BEFORE + ADDED}))
        self.assertEqual(text.count('runs-on:'), 1)
        self.assertEqual([p.name for p in WORKFLOWS.glob('cms*')], ['cms.yml'])

    def test_release_gate_names(self):
        self.assertLessEqual(set(rec_release_gate.SECURITY_STEPS), {n for n, _ in BEFORE})
        ci = read('ci.yml')
        for jobs in rec_release_gate.STEPS.values():
            for name in (n for names in jobs.values() for n in names):
                self.assertEqual(ci.count('      - name: %s\n' % name), 1, name)
        self.assertEqual(re.findall(r'^  ([a-z-]+):$', ci.split('\njobs:\n')[1], re.M),
                         ['regression', 'browser-acceptance', 'docker-smoke', 'public-docker-smoke'])
        self.assertTrue(ci.startswith('name: DSIG CI\n'))
        self.assertIn("python-version: ['3.10', '3.12']", ci)

    def test_push_to_main_never_cancelled(self):
        for name in ('ci.yml', 'cms.yml'):
            text = read(name)
            self.assertIn(CONCURRENCY, text)
            self.assertEqual(text.count('cancel-in-progress'), 1)
            self.assertIs(rec_release_gate.triggers_on_main(text), True)
            self.assertIn('permissions:\n  contents: read\n', text)

    def test_no_masking(self):
        for name in ('ci.yml', 'cms.yml', 'ci-public.yml', 'ci-business.yml'):
            text = read(name)
            self.assertIn(SHELL, text)
            # A command negated with "!" never triggers errexit.
            self.assertEqual(re.findall(r'^\s*! .*', text, re.M), [], name)

    def test_every_script_test_runs_on_push(self):
        commands = ''.join(re.sub(r'(?m)^\s*#.*', '', p.read_text(encoding='utf-8')) for p in WORKFLOWS.glob('*.yml')
                           if rec_release_gate.triggers_on_main(p.read_text(encoding='utf-8')))
        names = sorted(p.name for pattern in ('test-*', 'test_*') for p in (ROOT / 'scripts').glob(pattern) if p.is_file())
        self.assertGreater(len(names), 80)
        self.assertEqual([n for n in names if n not in commands], [])


if __name__ == '__main__':
    unittest.main()
