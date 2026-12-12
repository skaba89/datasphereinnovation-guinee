"""Business acceptance producer against real server processes, intact and deliberately broken."""
import contextlib
import importlib.util
import io
import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

from rec_business_evidence import CHECKS, FIELDS, review
from rec_transaction_journal import digest

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('rec_business_acceptance', ROOT / 'scripts/rec_business_acceptance.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

LAUNCH = """import json,sys,server,authentication
if sys.argv[1]=='unlimited':
    class Unlimited(dict):
        def setdefault(self,key,default=None):return []
    authentication.ATTEMPTS=Unlimited()
with server.connect(): pass
http=server.BoundedHTTPServer(('127.0.0.1',0),server.Handler)
print(json.dumps(http.server_address[1]),flush=True)
http.serve_forever()
"""


class Scanner:
    """Minimal clamd INSTREAM endpoint on a private Unix socket."""

    def __init__(self, path):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(path)
        self.sock.listen(16)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                peer, _ = self.sock.accept()
            except OSError:
                return
            with peer:
                data = b''
                while not data.endswith(b'\0\0\0\0'):
                    part = peer.recv(65536)
                    if not part:
                        break
                    data += part
                peer.sendall(b'stream: OK\0')


class AcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.base = Path(cls.tmp.name)
        cls.source = cls.base / 'app'
        cls.source.mkdir()
        for path in ROOT.glob('*.py'):
            if not path.name.startswith(('test_', 'rec_', 'prod_')):
                shutil.copy(path, cls.source)
        shutil.copytree(ROOT / 'dist', cls.source / 'dist')
        cls.scanner = Scanner(str(cls.base / 's'))
        cls.addClassCleanup(cls.scanner.sock.close)
        cls.token = secrets.token_urlsafe(48)
        cls.env = dict(PATH='/usr/local/bin:/usr/bin:/bin', HOME=str(cls.base), DSIG_ENV='REC', DSIG_CONTAINER='0',
                       DSIG_ADMIN_TOKEN=cls.token, DSIG_MFA_KEY=Fernet.generate_key().decode(),
                       DSIG_DOCUMENT_KEY=Fernet.generate_key().decode(), DSIG_CLAMD_SOCKET=str(cls.base / 's'),
                       DSIG_HTTPS_ORIGIN=tool.ORIGIN, PYTHONDONTWRITEBYTECODE='1')
        cls.seed = cls.base / 'seed.sqlite3'
        with cls.server(cls.source, cls.seed, 'unlimited') as client:
            cls.scenario = cls.provision(client)
        # Fixture only: allow the provisioning TOTP window to be used again at once.
        with closing(sqlite3.connect(cls.seed)) as db, db:
            db.execute('UPDATE mfa SET last_step=-1')

    @classmethod
    def provision(cls, client):
        with patch.object(tool.time, 'monotonic', side_effect=iter(range(0, 10**6, 100)).__next__):
            return tool.provision(client, cls.token)

    @classmethod
    @contextlib.contextmanager
    def server(cls, source, database, mode='limited'):
        child = subprocess.Popen([sys.executable, '-c', LAUNCH, mode], cwd=source, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, env=cls.env | {'DSIG_DB': str(database)})
        try:
            yield tool.Client(f'http://127.0.0.1:{json.loads(child.stdout.readline())}')
        finally:
            child.kill()
            child.wait()
            child.stdout.close()

    def copy(self):
        directory = tempfile.TemporaryDirectory(dir=self.base)
        self.addCleanup(directory.cleanup)
        target = Path(directory.name) / 'db.sqlite3'
        shutil.copy(self.seed, target)
        return Path(directory.name), target

    def measure(self, changes=(), write=True, scenario=None):
        directory, database = self.copy()
        source = self.source
        if changes:
            source = directory / 'app'
            shutil.copytree(self.source, source)
            for name, old, new in changes:
                text = (source / name).read_text(encoding='utf-8')
                self.assertEqual(text.count(old), 1, (name, old))
                (source / name).write_text(text.replace(old, new), encoding='utf-8')
        with self.server(source, database) as client:
            acceptance = tool.Acceptance(client, scenario or self.scenario, write=write)
            return acceptance.run(), acceptance.results

    def test_intact_server_passes_every_probe(self):
        checks, probes = self.measure()
        self.assertEqual(set(checks), CHECKS)
        self.assertEqual({(c, n) for c, r in probes.items() for n, v in r.items() if v is not True}, set())

    def test_read_only_run_never_reports_unexecuted_write_probes(self):
        directory, database = self.copy()

        def business():
            with closing(sqlite3.connect(database)) as db:
                tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
                return {t: db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in tables
                        if t not in ('access_events', 'sessions', 'sqlite_sequence')}
        before = business()
        with self.server(self.source, database) as client:
            checks = tool.Acceptance(client, self.scenario).run()
        self.assertEqual({c for c, v in checks.items() if not v}, {'tenant_isolation', 'rbac_negative'})
        self.assertEqual(business(), before)

    def test_write_probes_touch_only_the_synthetic_organisation(self):
        directory, database = self.copy()
        with self.server(self.source, database) as client:
            tool.Acceptance(client, self.scenario, write=True).run()
        with closing(sqlite3.connect(database)) as db:
            self.assertEqual(db.execute('SELECT organization_id,count(*) FROM customer_tickets GROUP BY 1').fetchall(),
                             [(self.scenario['a']['organization_id'], 1)])
            self.assertEqual(db.execute('SELECT count(*) FROM contact_mail').fetchone(), (0,))

    def broken(self, check, probe, *changes, only=True):
        checks, probes = self.measure(changes)
        self.assertIs(probes[check][probe], False, (check, probe))
        self.assertIs(checks[check], False)
        if only:
            self.assertEqual([c for c, v in checks.items() if not v], [check])

    def test_each_check_fails_on_a_broken_product(self):
        mutants = (
            ('authentication', 'wrong_password', ("authentication.py", "if not row or not row['verifier'] or not hmac.compare_digest(actual,row['verifier']):", "if not row:"), False),
            ('authentication', 'missing_otp', ('authentication.py', "otp=v.get('otp','');step=verify_code(plain,otp,m['last_step'])", "otp=v.get('otp','');step=verify_code(plain,otp,m['last_step']) if otp else m['last_step']"), True),
            ('authentication', 'replayed_otp', ('authentication.py', 'if step>last and', 'if'), True),
            ('authentication', 'logout_revokes', ('authentication.py', "db.execute('DELETE FROM sessions WHERE token_hash=?',(accounts.digest(token[7:]),))", 'pass'), True),
            ('authentication', 'cookie_attributes', ('authentication.py', 'HttpOnly; ', ''), True),
            ('tenant_isolation', 'contracts', ('client_portal.py', 'WHERE l.organization_id=? ORDER BY m.start_date', 'WHERE (1 OR l.organization_id=?) ORDER BY m.start_date'), True),
            ('tenant_isolation', 'ticket_isolated', ('client_portal.py', 'WHERE t.organization_id=?', 'WHERE (1 OR t.organization_id=?)'), True),
            ('tenant_isolation', 'scope_override', ('client_portal.py', "if set(query)-{'kind','page','q'} or any", 'if any'), True),
            ('tenant_isolation', 'object_ids', ('accounts.py', "{'client-portal':'RW'}", "{'client-portal':'RW','quotes':'R'}"), False),
            ('cms_read', 'pages', ('dist/en.html', '</body>', '<!-- --></body>'), True),
            ('cms_read', 'headers', ('server.py', '"X-Frame-Options", "DENY"', '"X-Frame-Options", "SAMEORIGIN"'), True),
            ('crm_read', 'overview', ('client_overview.py', 'WHERE l.organization_id=? ORDER BY', 'WHERE l.organization_id<>? ORDER BY'), False),
            ('crm_read', 'directory', ('organizations.py', 'ORDER BY name_key,id LIMIT 25', 'AND 0 ORDER BY name_key,id LIMIT 25'), True),
            ('finance_reconciliation', 'ledger', ('billing.py', "x.update(paid=str(paid),balance=str(due),", "x.update(paid=str(paid),balance=str(due+1),"), True),
            ('finance_reconciliation', 'cash', ('treasury.py', "bucket(r[0])['received']+=Decimal(r[1])", "bucket(r[0])['received']+=2*Decimal(r[1])"), True),
            ('finance_reconciliation', 'portal', ('client_portal.py', "balance=str(Decimal(item['amount'])-paid-credit)", "balance=item['amount']"), True),
            ('documents_read', 'download', ('documents.py', 'h.end_headers();h.wfile.write(data);return', "h.end_headers();h.wfile.write(data[:-1]+b'x');return"), True),
            ('documents_read', 'denied', ('accounts.py', "'tenders':'RW','consultants':'R'}", "'tenders':'RW','consultants':'R','documents':'R'}"), False),
            ('rbac_negative', 'roles', ('accounts.py', "{'billing':'RW','missions':'R'}", "{'billing':'RW','missions':'R','requests':'R'}"), True),
            ('rbac_negative', 'write_roles', ('accounts.py', "    return ('R' if method=='GET' else 'W') in mode", "    return method!='GET' or 'R' in mode"), True),
            ('rbac_negative', 'missing_origin', ('accounts.py', "if h.command!='GET' and h.headers.get('Origin')!=h.expected_origin():", 'if False:'), True),
            ('audit_read', 'refusal', ('accounts.py', "event(db,h.actor,'AUTORISE' if permit else 'REFUSE',", "event(db,h.actor,'AUTORISE',"), True),
            ('audit_read', 'document', ('documents.py', "accounts.event(db,h.actor,'DOCUMENT_TELECHARGE',oid)", 'pass'), True),
            ('audit_read', 'failed_login', ('authentication.py', "if row:accounts.event(db,row['username'],'CONNEXION_REFUSEE','auth')", 'pass'), True),
        )
        self.assertEqual({m[0] for m in mutants}, CHECKS)
        for check, probe, change, only in mutants:
            with self.subTest(check=check, probe=probe):
                self.broken(check, probe, change, only=only)

    def test_unreachable_server_is_all_false(self):
        with closing(socket.socket()) as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        checks = tool.Acceptance(tool.Client(f'http://127.0.0.1:{port}'), self.scenario, write=True).run()
        self.assertEqual(checks, dict.fromkeys(CHECKS, False))

    def test_every_registered_probe_is_required(self):
        acceptance = tool.Acceptance(tool.Client(), self.scenario)
        self.assertEqual(set(acceptance.checks().values()), {False})
        for check, names in acceptance.results.items():
            for missing in names:
                acceptance.results[check] = {n: n != missing for n in names}
                self.assertIs(acceptance.checks()[check], False)

    def test_bound_document_and_generation_drift(self):
        binding = dict(transaction_id='a' * 32, release_id='b' * 40, journal_head='c' * 64, generation_sha256='d' * 64)
        for values, expected in ((['d' * 64] * 2, True), (['d' * 64, 'e' * 64], False), (['e' * 64], False), ([], False)):
            with self.subTest(values=values):
                _, database = self.copy()
                with self.server(self.source, database) as client:
                    report, _, _ = tool.produce(client, self.scenario, binding, write=True, measure=iter(values).__next__)
                self.assertEqual(set(report), FIELDS)
                self.assertEqual(report['checks'], dict.fromkeys(CHECKS, expected))
                self.assertEqual(review(report, **binding, expected_sha256=digest(report))['status'], 'PASS' if expected else 'BLOCKED')

    def test_candidate_report_is_not_live_evidence(self):
        _, database = self.copy()
        with self.server(self.source, database) as client:
            report, _ = tool.candidate(client, self.scenario, 'b' * 40, write=True)
        self.assertEqual(report['status'], 'PASS')
        self.assertNotEqual(set(report), FIELDS)

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tool.main(list(args))
        return code, out.getvalue()

    def test_cli_private_input_and_no_secret_output(self):
        directory, database = self.copy()
        private, output = directory / 'in.json', directory / 'out.json'
        tool.write_private(private, self.scenario)
        with self.server(self.source, database) as client:
            args = ['run', '--candidate', '--write-probes', '--release-id', 'b' * 40,
                    '--base-url', f'http://127.0.0.1:{client.port}', '--private-input', str(private), '--output', str(output)]
            os.chmod(private, 0o640)
            self.assertEqual(self.cli(*args)[0], 1)
            self.assertFalse(output.exists())
            os.chmod(private, 0o600)
            code, printed = self.cli(*args)
            self.assertEqual((code, json.loads(printed)['status']), (0, 'PASS'))
            self.assertEqual(os.stat(output).st_mode & 0o777, 0o600)
            for account in self.scenario['accounts'].values():
                for secret in (account['password'], account['totp_secret']):
                    self.assertNotIn(secret, printed + output.read_text())
            self.assertEqual(self.cli(*args)[0], 1)
            link = directory / 'link.json'
            link.symlink_to(private)
            with self.assertRaises(OSError):
                tool.read_secret(link)

    def test_targets_outside_loopback_refused(self):
        for base in ('https://rec.dsig-consulting.com', 'http://localhost:8300', 'http://10.0.0.1:8300',
                     'http://127.0.0.1:8300/x', 'http://u:p@127.0.0.1:8300', 'http://127.0.0.1.example.com'):
            with self.subTest(base=base), self.assertRaises(ValueError):
                tool.Client(base)
        with self.assertRaises(ValueError):
            tool.Client(origin='https://dsig-consulting.com')

    def test_scenario_is_strict(self):
        for change in (dict(schema=2), dict(extra=1), dict(b=self.scenario['a']),
                       dict(a=self.scenario['a'] | {'name': 'Real client'}), dict(a=self.scenario['a'] | {'paid': '0'})):
            with self.subTest(change=list(change)), self.assertRaises((ValueError, KeyError)):
                tool.check_scenario(self.scenario | change)


if __name__ == '__main__':
    unittest.main()
