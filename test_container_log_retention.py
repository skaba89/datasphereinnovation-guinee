import datetime as dt
import io
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import container_log_retention as clr

NOW = dt.datetime(2027, 12, 3, tzinfo=dt.timezone.utc)


class RetentionTests(unittest.TestCase):
    def test_audit_uses_exact_utc_cutoff(self):
        calls = []
        def reader(name, cutoff):
            calls.append((name, cutoff))
            return 2
        self.assertEqual(clr.run(['dsig-public-vitrine-1'], 365, False, NOW, reader),
                         {'dsig-public-vitrine-1': 2})
        self.assertEqual(calls, [('dsig-public-vitrine-1', dt.datetime(2026, 12, 3, tzinfo=dt.timezone.utc))])

    def test_apply_fails_before_any_docker_access(self):
        with patch.object(clr.subprocess, 'run') as command:
            with self.assertRaises(ValueError):
                clr.run(['dsig-public-vitrine-1'], 365, True)
            command.assert_not_called()

    def test_invalid_inputs_fail_before_reader(self):
        for names, days in [(['../etc'], 365), (['--help'], 365), (['ok', 'bad\n'], 365),
                            (['ok'], 0), (['ok'], True), (['ok'], '365'), ([], 365)]:
            with self.subTest(names=names, days=days):
                with self.assertRaises(ValueError):
                    clr.run(names, days, False, NOW, lambda *args: self.fail('unexpected read'))

    def test_invalid_scope_never_reads_docker(self):
        for names in ('vitrine', ['ok', None], ['ok', 'ok'], None):
            with self.subTest(names=names):
                with self.assertRaises(ValueError):
                    clr.run(names, 365, False, NOW, lambda *args: self.fail('unexpected read'))

    def test_invalid_clock_never_reads_docker(self):
        for clock in ('invalid', '', 0, False, NOW.replace(tzinfo=None)):
            with self.assertRaises(ValueError):
                clr.run(['ok'], 365, False, clock, lambda *args: self.fail('unexpected read'))

    def test_invalid_reader_counts_fail_closed(self):
        for count in (-1, True, None, '1'):
            with self.subTest(count=count):
                with self.assertRaises(ValueError):
                    clr.run(['ok'], 365, False, NOW, lambda *args: count)

    def test_supported_cli_counts_both_streams(self):
        result = subprocess.CompletedProcess([], 0,
            b'2026-01-01T00:00:00.123456789Z SECRET\ncontinuation\n',
            b'2026-01-02T00:00:00Z error\n')
        with patch.object(clr.subprocess, 'run', return_value=result) as command:
            self.assertEqual(clr.count_old('vitrine', NOW), 2)
            command.assert_called_once_with(
                ['docker', 'logs', '--timestamps', '--until', NOW.isoformat(), 'vitrine'],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=60)

    def test_daemon_error_does_not_expose_payload(self):
        error = subprocess.CalledProcessError(1, ['docker'], stderr=b'SECRET')
        with patch.object(clr.subprocess, 'run', side_effect=error):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(clr.main(['vitrine']), 1)
            self.assertNotIn('SECRET', out.getvalue() + err.getvalue())
            self.assertIn('BLOCKED', err.getvalue())

    def test_timeout_fails_closed(self):
        with patch.object(clr.subprocess, 'run', side_effect=subprocess.TimeoutExpired('docker', 60)):
            with redirect_stderr(io.StringIO()):
                self.assertEqual(clr.main(['vitrine']), 1)

    def test_cli_never_claims_enforcement(self):
        with patch.object(clr.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, b'', b'')):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(clr.main(['vitrine']), 0)
            self.assertIn('retention not enforced', out.getvalue())


if __name__ == '__main__':
    unittest.main()
