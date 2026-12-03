import datetime as dt
import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import container_log_retention as clr

NOW = dt.datetime(2027, 12, 3, tzinfo=dt.timezone.utc)
ANY = re.compile(r'.*-json\.log$')


def line(stamp, text='x'):
    return (json.dumps({'log': text + '\n', 'stream': 'stderr', 'time': stamp}) + '\n').encode()


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, 'c-json.log')

    def write(self, path, *lines):
        with open(path, 'wb') as f:
            f.write(b''.join(lines))

    def read(self, path):
        with open(path, 'rb') as f:
            return f.read()

    def run_purge(self, apply=True, days=365):
        return clr.run(['dsig-public-vitrine-1'], days, apply, now=NOW, inspect=lambda c: self.path, pattern=ANY)

    def test_dry_run_counts_without_writing(self):
        old, new = line('2026-11-01T10:00:00.1Z', 'old'), line('2027-11-01T10:00:00.1Z', 'new')
        self.write(self.path, old, new)
        self.assertEqual(self.run_purge(apply=False), {'dsig-public-vitrine-1': 1})
        self.assertEqual(self.read(self.path), old + new)

    def test_apply_keeps_recent_lines_in_place(self):
        old, new = line('2026-11-01T10:00:00.123456789Z', 'old'), line('2027-01-01T00:00:00Z', 'new')
        self.write(self.path, old, new)
        inode = os.stat(self.path).st_ino
        self.assertEqual(self.run_purge(), {'dsig-public-vitrine-1': 1})
        self.assertEqual(self.read(self.path), new)
        self.assertEqual(os.stat(self.path).st_ino, inode, 'active file must keep its inode')

    def test_cutoff_boundary_and_undatable_lines_are_kept(self):
        edge = line('2026-12-03T00:00:00Z', 'edge')
        self.write(self.path, b'not json\n', edge, line('2026-12-02T23:59:59Z', 'old'))
        self.assertEqual(self.run_purge(), {'dsig-public-vitrine-1': 1})
        self.assertEqual(self.read(self.path), b'not json\n' + edge)

    def test_rotated_files_rewritten_or_removed(self):
        new = line('2027-06-01T00:00:00Z', 'new')
        self.write(self.path, new)
        self.write(self.path + '.1', line('2027-01-01T00:00:00Z'), line('2026-01-01T00:00:00Z'))
        self.write(self.path + '.2', line('2025-01-01T00:00:00Z'))
        self.write(os.path.join(self.dir, 'other.log.1'), line('2020-01-01T00:00:00Z'))
        self.assertEqual(self.run_purge(), {'dsig-public-vitrine-1': 2})
        self.assertEqual(self.read(self.path + '.1'), line('2027-01-01T00:00:00Z'))
        self.assertFalse(os.path.exists(self.path + '.2'))
        self.assertTrue(os.path.exists(os.path.join(self.dir, 'other.log.1')), 'unrelated files untouched')
        self.assertEqual([n for n in os.listdir(self.dir) if n.startswith('.retention-')], [])

    def test_nothing_to_drop_leaves_file_untouched(self):
        self.write(self.path, line('2027-11-30T00:00:00Z'))
        before = os.stat(self.path).st_mtime_ns
        self.assertEqual(self.run_purge(), {'dsig-public-vitrine-1': 0})
        self.assertEqual(os.stat(self.path).st_mtime_ns, before)

    def test_refuses_bad_names_paths_and_days(self):
        with self.assertRaises(ValueError):
            clr.log_path('../etc', lambda c: self.path)
        with self.assertRaises(ValueError):
            clr.log_path('vitrine', lambda c: '/etc/shadow')
        with self.assertRaises(ValueError):
            clr.log_path('vitrine', lambda c: '/var/lib/docker/containers/%s/%s-json.log.1' % ('a' * 64, 'a' * 64))
        self.assertEqual(clr.log_path('vitrine', lambda c: '/var/lib/docker/containers/%s/%s-json.log' % ('a' * 64, 'a' * 64)),
                         '/var/lib/docker/containers/%s/%s-json.log' % ('a' * 64, 'a' * 64))
        for days in (0, -1, '365'):
            with self.assertRaises(ValueError):
                self.run_purge(days=days)

    def test_cli_prints_counts_never_content(self):
        self.write(self.path, line('2020-01-01T00:00:00Z', 'SECRET-PAYLOAD'))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = clr.main(['--days', '365', '../bad'])
        self.assertEqual(code, 1)
        self.assertIn('BLOCKED: invalid container name', err.getvalue())
        self.assertNotIn('SECRET-PAYLOAD', out.getvalue() + err.getvalue())


if __name__ == '__main__':
    unittest.main()
