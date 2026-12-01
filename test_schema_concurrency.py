"""First connections racing on a new or older database must all succeed."""
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path

import crm_emails
import server

ROOT = Path(server.__file__).resolve().parent
WORKER = ("import sys,server\nsys.stdin.readline()\n"
          "with server.connect(sys.argv[1]) as db: db.execute('SELECT 1')\n")
OLD = ("CREATE TABLE requests (id TEXT PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
       "nom TEXT NOT NULL, org TEXT NOT NULL, email TEXT NOT NULL, besoin TEXT NOT NULL, solution TEXT NOT NULL, "
       "message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'NOUVELLE')")


class SchemaConcurrencyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def database(self, number, old):
        path = self.root / ('%d.sqlite3' % number)
        if old:
            with closing(sqlite3.connect(path)) as db:
                db.execute(OLD)
                db.execute("INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES('1','n','o','e','b','s','m')")
                db.commit()
        return path

    def check(self, path, old):
        with closing(sqlite3.connect(path)) as db:
            columns = [r[1] for r in db.execute('PRAGMA table_info(requests)')]
            self.assertEqual(columns.count('telephone'), 1)
            self.assertEqual(db.execute('SELECT count(*) FROM email_templates').fetchone(), (len(crm_emails.DEFAULTS),))
            self.assertEqual(db.execute('SELECT id,telephone FROM requests').fetchall(), [('1', '')] if old else [])
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchall(), [('ok',)])

    def test_threads(self):
        for number in range(12):
            old = number % 2 == 1
            path = self.database(number, old)
            barrier, errors = threading.Barrier(8), []

            def run():
                try:
                    barrier.wait()
                    server.connect(path).close()
                except Exception as error:
                    errors.append(error)
            threads = [threading.Thread(target=run) for _ in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            self.check(path, old)

    def test_processes(self):
        for number in range(2):
            path = self.database(number, number == 1)
            children = [subprocess.Popen([sys.executable, '-B', '-c', WORKER, str(path)], cwd=ROOT, text=True,
                                         stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                        for _ in range(6)]
            for child in children:
                child.stdin.write('go\n')
                child.stdin.flush()
            for child in children:
                self.assertEqual(child.communicate(timeout=60)[1], '')
                self.assertEqual(child.returncode, 0)
            self.check(path, number == 1)

    def test_migrated_database_takes_no_write_lock(self):
        path = self.database(0, False)
        server.connect(path).close()
        with closing(sqlite3.connect(path)) as holder:
            holder.execute('BEGIN IMMEDIATE')
            server.connect(path).close()


if __name__ == '__main__':
    unittest.main()
