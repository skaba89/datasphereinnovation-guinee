import base64
import copy
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import rec_release_gate as g
from rec_authority_revocation import entry, genesis, parse
from rec_business_evidence import CHECKS
from rec_ci_qualification_evidence import LIFECYCLE, bind
from rec_ci_run_verification import JOBS
from rec_dynamic_alert_policy import FLAGS, RUNTIME, TOP
from rec_transaction_journal import canonical as line, digest

NOW = datetime.now(timezone.utc).replace(microsecond=0)
IMAGE = 'sha256:' + 'b' * 64
NAME = 'dsig.dsigbak'


def at(**delta):
    return (NOW - timedelta(**delta)).strftime('%Y-%m-%dT%H:%M:%SZ')


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), g.Path(__file__).parent / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pack(**members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name, raw in members.items():
            archive.writestr(zipfile.ZipInfo(name + '.json'), raw)
    return buffer.getvalue()


@unittest.skipUnless(shutil.which('git'), 'git required')
class GateCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.keys = {r: Ed25519PrivateKey.generate() for r in ('rehearsal', 'operational', 'business')}
        cls.pub = {r: k.public_key().public_bytes_raw() for r, k in cls.keys.items()}
        repo = cls.root / 'repo'
        texts = {p: b'# title\n' + b'x' * 300 for p in g.DOCUMENTS}
        texts.update({p: b'on:\n  push:\n    branches: [main]\n'
                      for p in (g.CI, g.TRANSACTION, g.AUDIT, g.CMS)})
        texts.update({p: b'cryptography==50.0.0\n' for p in g.COVERAGE['3.12']})
        texts[g.TRUST] = json.dumps(dict(schema_version=1, environment='REC', **{
            r + '_pin': g.sha(k) for r, k in cls.pub.items()})).encode()
        for path, raw in texts.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_bytes(raw)
        cls.repo = repo
        cls.git('init', '-q')
        cls.commit = cls.commit_all()

    @classmethod
    def git(cls, *args):
        return subprocess.run(['git', '-C', str(cls.repo), '-c', 'user.name=t', '-c', 'user.email=t@t.invalid',
                               '-c', 'core.autocrlf=false', '-c', 'commit.gpgsign=false', *args], check=True,
                              stdout=subprocess.PIPE).stdout.decode().strip()

    @classmethod
    def commit_all(cls):
        cls.git('add', '-A')
        cls.git('commit', '-q', '-m', 'x')
        return cls.git('rev-parse', 'HEAD')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.dir = Path(temporary.name)
        (self.dir / 'copy').mkdir()
        self.archive, self.remote = self.dir / NAME, self.dir / 'copy' / NAME
        self.archive.write_bytes(b'encrypted')
        self.remote.write_bytes(b'encrypted')
        for role, name in (('rehearsal', 'authority'), ('operational', 'operational'), ('business', 'business')):
            (self.dir / ('rec-%s-public.raw' % name)).write_bytes(self.pub[role])
        self.revocations = genesis(at(days=30))
        self.page = 100
        self.drift = None
        self.build()

    def build(self):
        commit = self.commit
        paths = (g.CI, g.TRANSACTION, g.AUDIT, g.CMS)
        repository = dict(full_name=g.REPOSITORY)
        self.runs = [dict(id=i, path=p, event='push', head_branch='main', head_sha=commit, status='completed',
                          conclusion='success', run_attempt=1, updated_at=at(hours=1), repository=repository,
                          head_repository=repository) for i, p in enumerate(paths, 1)]
        names = {n for part in g.STEPS.values() for steps in part.values() for n in steps}
        names |= {'Preserve consolidated REC qualification evidence',
                  'Export qualified immutable REC candidate image', 'Preserve immutable REC candidate image'}
        names |= set(g.SECURITY_STEPS)
        steps = [dict(name=n, status='completed', conclusion='success') for n in sorted(names)]
        self.jobs = {i: [dict(id=i * 10 + n, name=name, run_id=i, run_attempt=1, head_sha=commit, status='completed',
                              conclusion='success', steps=copy.deepcopy(steps))
                         for n, name in enumerate(sorted(JOBS) if i == 1 else
                                                   ['qualification'] if i == 4 else ['one'])] for i in (1, 2, 3, 4)}
        raw = json.dumps(dict(revision=commit, image_id=IMAGE, scope='github_hosted_synthetic_docker',
                              existing_inventory_unchanged=True, fixture_journal=True, lifecycle=LIFECYCLE,
                              production_authorized=False, activation_executed=False)).encode()
        bound = bind(raw, revision=commit, image=IMAGE, repository=g.REPOSITORY, run_id='1', attempt='1',
                     event='push', ref='refs/heads/main')
        same = dict(a=1)
        self.transaction = dict(schema_version=1, git_commit=commit, scope='rec_transaction_real_docker',
                                docker_version='x', protected_unchanged=True, volume_preserved=True,
                                synthetic_attestations=True, status='PASS', production_authorized=False,
                                scenarios={n: dict(status='PASS', expected=same, observed=same, seconds=1)
                                           for n in g.SCENARIOS + ('revoked_authority',)})
        self.audit = dict(schema_version=1, scope='rec_dependency_audit', git_commit=commit, tool='pip-audit',
                          tool_version='2.9.0', platform='Linux', created_at=at(hours=1), vulnerabilities=0, status='PASS',
                          dependencies=[dict(name='cryptography', version='50.0.0', vulns=[])],
                          production_authorized=False)
        self.qualification = pack(report=raw, evidence=json.dumps(bound).encode())
        self.audits = {}
        self.compare = dict(status='ahead', base_commit=dict(sha=commit))
        self.inspect = dict(Id=IMAGE, Config=dict(User='10001:10001', Labels={
            'org.opencontainers.image.revision': commit}))
        archive = g.sha(b'encrypted')
        receipt = dict(schema_version=1, scope='rec_b2_independent_download', archive=NAME, object='rec/2026/12/' + NAME,
                       sha256=archive, size=9, started_at=at(hours=1), duration_seconds=1.5,
                       production_authorized=False)
        restore = dict(schema_version=1, scope='rec_independent_restore', status='PASS', archive_sha256=archive,
                       remote_archive_sha256=archive, created_at=at(hours=1), rpo_seconds=5.0, rto_seconds=2.0,
                       checks=dict.fromkeys(g.RESTORE_CHECKS, True), production_authorized=False, differences=[],
                       releases=[dict(release='sha256:' + 'a' * 64), dict(release=IMAGE)])
        self.reports = dict(
            local_backup=dict(archive=NAME, archive_sha256=archive, archive_size=9, encrypted=True,
                              created_at=at(hours=2), production_authorized=False),
            remote_backup=dict(receipt, receipt_sha256=digest(receipt)),
            independent_restore=dict(restore, evidence_sha256=digest(restore)),
            business_validation=dict(scope='rec_business_acceptance_isolated', status='PASS', isolated=True,
                                     synthetic_data=True, qualification_report_sha256=g.sha(raw),
                                     checks=dict.fromkeys(CHECKS, True), production_authorized=False),
            authorization_readiness=dict(scope='rec_authorization_readiness',
                                         revocation_head=parse(self.revocations)[-1]['hash'],
                                         operational_ledger_ready=True, rehearsal_ledger_ready=True,
                                         private_keys_offline=True, production_authorized=False),
            supervision=dict(monitor=dict(scope='dynamic_rec_monitor', status='PASS', checks=dict.fromkeys(TOP, True),
                                          runtime_checks=dict.fromkeys(RUNTIME, True), **FLAGS),
                             health=dict(environment='REC', status='PASS', checks=dict.fromkeys(g.HEALTH, 'PASS'),
                                         production_authorized=False)))
        self.payloads = {c: g.build_payload(c, commit, IMAGE, r, at(minutes=5)) for c, r in self.reports.items()}
        (self.dir / 'rec-authority-revocations.jsonl').write_bytes(self.revocations)
        self.sign()

    def sign(self, **signers):
        for control, p in self.payloads.items():
            p['report_sha256'] = g.sha(g.canonical(p['report']))
            key = signers.get(control) or self.keys[g.SIGNED[control]]
            self.put(control, dict(payload=p, signature=base64.b64encode(key.sign(g.canonical(p))).decode()))

    def put(self, control, data):
        (self.dir / (control + '.json')).write_bytes(g.canonical(data))

    def artifacts(self, run):
        zips = {1: {'dsig-rec-qualification-1-1': (101, self.qualification), 'dsig-rec-image-1-1': (102, b'x')},
                2: {'rec-transaction-qualification-2-1':
                    (201, pack(**{'rec-transaction-qualification': json.dumps(self.transaction)}))},
                3: {'dependency-audit-3-1-py' + v: (301 + n, pack(**{'dependency-audit': json.dumps(
                    {**dict(requirements={
                        p: g.sha((self.repo / p).read_bytes()) for p in g.COVERAGE[v]}), **self.audit,
                        'python': v + '.7', **self.audits.get(v, {})})}))
                    for n, v in enumerate(g.COVERAGE) if self.audits.get(v, {}) is not None}}
        self.zips = {i: raw for i, raw in zips.get(run, {}).values()}
        return [dict(id=i, name=n, expired=False, digest='sha256:' + g.sha(raw), size_in_bytes=len(raw),
                     workflow_run=dict(id=run, head_sha=self.commit, head_branch='main'))
                for n, (i, raw) in zips.get(run, {}).items()]

    def respond(self, path):
        parts, query = urlsplit(path).path.split('/'), parse_qs(urlsplit(path).query)
        if parts[0] == 'commits':
            return dict(sha=parts[1])
        if parts[0] == 'compare':
            return self.compare
        if parts[-1] == 'zip':
            self.artifacts(int(parts[2]) // 100)
            return self.zips[int(parts[2])]
        rows, key = ((self.jobs[int(parts[2])], 'jobs') if parts[-1] == 'jobs' else
                     (self.artifacts(int(parts[2])), 'artifacts') if parts[-1] == 'artifacts' else
                     (self.runs, 'workflow_runs'))
        page = int(query['page'][0])
        if key == 'workflow_runs' and self.drift and page == 1:
            self.drift -= 1
            if not self.drift:
                rows[0]['run_attempt'] = 2
        if key == 'workflow_runs' and self.page is None and page > 1:
            return dict(total_count=len(rows), workflow_runs=[])
        size = self.page or 5
        return dict(total_count=len(rows), **{key: rows[(page - 1) * size:page * size]})

    def execute(self, args, timeout=60):
        if args[0] == 'gh':
            self.assertEqual(args[1:6], ['api', '--hostname', 'github.com', '--method', 'GET'])
            data = self.respond(args[-1].split(g.REPOSITORY + '/', 1)[1])
            return data if type(data) is bytes else json.dumps(data).encode()
        if args[0] == 'docker':
            self.assertEqual(args[1:], ['image', 'inspect', IMAGE])
            if self.inspect is None:
                raise g.Missing('absent')
            return json.dumps([self.inspect]).encode()
        return self.real(args, timeout)

    def gate(self, **options):
        self.real = g.execute
        options = dict(dict(repo=self.repo, archive=self.archive, remote_copy=self.remote, now=NOW), **options)
        with patch.object(g, 'execute', self.execute), patch.object(g.shutil, 'which', lambda n: n):
            return g.Gate(options.pop('commit', self.commit), options.pop('image', IMAGE), self.dir, **options).evaluate()

    def check(self, control, status, decision=None, **options):
        report = self.gate(**options)
        self.assertEqual(report['controls'][control]['status'], status, report['controls'][control])
        self.assertEqual(report['decision'], decision or {'FAIL': 'NO-GO', 'MISSING': 'BLOCKED'}[status])
        return report


class ReleaseGateTests(GateCase):
    def test_go_only_when_everything_is_verified(self):
        report = self.gate()
        self.assertEqual({n: c['reason'] for n, c in report['controls'].items() if c['status'] != 'PASS'}, {})
        self.assertEqual((report['decision'], report['passed'], report['total']), ('GO', 18, 18))
        for flag in ('production_authorized', 'operational_permit', 'activation_executed', 'startup_authorized'):
            self.assertIs(report[flag], False)
        self.assertIn('GO', g.markdown(report))

    def test_every_control_missing_or_false_prevents_go(self):
        for name in g.CONTROLS:
            for error, decision in ((g.Missing('x'), 'BLOCKED'), (g.Failed('x'), 'NO-GO'), (KeyError('x'), 'BLOCKED')):
                with self.subTest(name=name, error=error), patch.object(g.Gate, name, side_effect=error):
                    report = self.gate()
                    self.assertEqual(report['decision'], decision)

    def test_severity(self):
        ok = {n: dict(status='PASS') for n in g.CONTROLS}
        self.assertEqual(g.decide(ok), 'GO')
        self.assertEqual(g.decide({k: v for k, v in ok.items() if k != 'supervision'}), 'BLOCKED')
        self.assertEqual(g.decide(dict(ok, supervision=dict(status='MISSING'), git_commit=dict(status='FAIL'))), 'NO-GO')

    def test_each_evidence_file_absent(self):
        for control in g.SIGNED:
            with self.subTest(control):
                path = self.dir / (control + '.json')
                raw = path.read_bytes()
                path.unlink()
                self.check(control, 'MISSING')
                path.write_bytes(raw)

    def test_each_evidence_stale_future_or_other_target(self):
        for control, age in g.MAX_AGE.items():
            for field, value, status in (('observed_at', (NOW - age - timedelta(seconds=1)), 'MISSING'),
                                         ('observed_at', NOW + timedelta(hours=1), 'MISSING'),
                                         ('git_commit', 'c' * 40, 'FAIL'), ('image_id', 'sha256:' + 'c' * 64, 'FAIL'),
                                         ('production_authorized', True, 'FAIL'), ('control', 'other', 'MISSING')):
                with self.subTest(control, field=field):
                    self.build()
                    self.payloads[control][field] = (value.strftime('%Y-%m-%dT%H:%M:%SZ')
                                                     if isinstance(value, datetime) else value)
                    self.sign()
                    self.check(control, status)

    def test_unsigned_forged_and_wrong_signer(self):
        for control, role in g.SIGNED.items():
            with self.subTest(control):
                self.build()
                self.put(control, self.reports[control])
                self.check(control, 'MISSING')
                self.put(control, dict(payload=self.payloads[control], signature=base64.b64encode(bytes(64)).decode()))
                self.check(control, 'FAIL')
                self.sign(**{control: Ed25519PrivateKey.generate()})
                self.check(control, 'FAIL')
                other = 'business' if role == 'operational' else 'operational'
                self.sign(**{control: self.keys[other]})
                self.check(control, 'FAIL')

    def test_all_true_json_never_goes(self):
        for control in g.SIGNED:
            (self.dir / (control + '.json')).write_text(json.dumps(dict(
                status='PASS', decision='GO', git_commit=self.commit, image_id=IMAGE, verified=True, signature=True)))
        self.assertEqual(self.gate()['decision'], 'BLOCKED')

    def test_duplicate_keys_and_non_finite(self):
        path = self.dir / 'local_backup.json'
        raw = path.read_bytes()
        for bad in (raw[:-1] + b',"signature":"x"}', b'{"payload":NaN,"signature":""}', b'[]', b'\xff'):
            path.write_bytes(bad)
            self.check('local_backup', 'MISSING')

    @unittest.skipUnless(hasattr(os, 'O_NOFOLLOW'), 'POSIX')
    def test_symlinked_evidence(self):
        path = self.dir / 'supervision.json'
        path.rename(self.dir / 'moved')
        path.symlink_to(self.dir / 'moved')
        self.check('supervision', 'MISSING')

    def test_each_boolean_claim_false(self):
        def walk(value, trail=()):
            for key, item in value.items():
                if item is True or item is False:
                    yield trail + (key,)
                elif isinstance(item, dict):
                    yield from walk(item, trail + (key,))
        for control, report in copy.deepcopy(self.reports).items():
            for trail in walk(report):
                with self.subTest(control, trail=trail):
                    self.build()
                    target = self.payloads[control]['report']
                    node = target
                    for key in trail[:-1]:
                        node = node[key]
                    node[trail[-1]] = not node[trail[-1]]
                    for key in ('receipt_sha256', 'evidence_sha256'):
                        if key in target:
                            target[key] = digest({k: v for k, v in target.items() if k != key})
                    self.sign()
                    self.check(control, 'FAIL')

    def test_archives_are_rehashed(self):
        self.check('local_backup', 'MISSING', archive=None)
        self.check('remote_backup', 'MISSING', remote_copy=None)
        self.check('remote_backup', 'FAIL', remote_copy=self.archive)
        self.remote.write_bytes(b'different')
        self.check('remote_backup', 'FAIL')
        self.archive.write_bytes(b'different')
        self.check('local_backup', 'FAIL')
        self.assertNotEqual(self.gate()['controls']['independent_restore']['status'], 'PASS')

    def test_candidate_must_have_started_on_restored_data(self):
        report = self.payloads['independent_restore']['report']
        report['releases'][1]['release'] = 'sha256:' + 'd' * 64
        report['evidence_sha256'] = digest({k: v for k, v in report.items() if k != 'evidence_sha256'})
        self.sign()
        self.check('data_compatibility', 'MISSING')

    def test_business_bound_to_ci_qualification(self):
        self.payloads['business_validation']['report']['qualification_report_sha256'] = 'e' * 64
        self.sign()
        self.check('business_validation', 'FAIL')

    def test_revoked_or_swapped_authority(self):
        records = parse(self.revocations)
        self.revocations += entry(records, role='business', pin=g.sha(self.pub['business']), reason='compromise',
                                  revoked_at=at(hours=1))
        self.build()
        self.check('supervision', 'FAIL')
        self.revocations = genesis(at(days=30))
        self.build()
        (self.dir / 'rec-operational-public.raw').write_bytes(bytes(32))
        self.check('supervision', 'FAIL')

    def test_run_states(self):
        for i in range(len(self.runs)):
            for field, value, status in (('status', 'in_progress', 'MISSING'), ('status', 'queued', 'MISSING'),
                                         ('conclusion', 'failure', 'FAIL'), ('conclusion', 'cancelled', 'FAIL'),
                                         ('conclusion', 'skipped', 'MISSING'), ('conclusion', None, 'FAIL'),
                                         ('head_sha', 'c' * 40, 'MISSING'), ('head_branch', 'feature', 'MISSING'),
                                         ('event', 'pull_request', 'MISSING'), ('updated_at', at(days=31), 'MISSING')):
                with self.subTest(i=i, field=field, value=value):
                    self.build()
                    self.runs[i][field] = value
                    self.check('required_ci', status)
            self.build()
            del self.runs[i]
            self.check('required_ci', 'MISSING')

    def test_extra_failed_run_on_second_page(self):
        self.runs += [dict(copy.deepcopy(self.runs[-1]), id=1000 + i, path='.github/workflows/extra.yml')
                      for i in range(150)]
        self.assertEqual(self.gate()['decision'], 'GO')
        self.runs[-1]['conclusion'] = 'failure'
        self.check('required_ci', 'FAIL')

    def test_truncated_pages(self):
        self.runs += [dict(copy.deepcopy(self.runs[-1]), id=1000 + i, path='.github/workflows/extra.yml')
                      for i in range(8)]
        self.assertEqual(self.gate()['decision'], 'GO')
        self.page = None
        self.check('required_ci', 'MISSING')

    def test_ci_change_during_review(self):
        self.drift = 2
        self.assertEqual(self.gate()['decision'], 'BLOCKED')

    def test_jobs_and_steps(self):
        for index, job in enumerate(self.jobs[1]):
            for field, value, status in (('status', 'in_progress', 'MISSING'), ('conclusion', 'failure', 'FAIL'),
                                         ('head_sha', 'c' * 40, 'MISSING'), ('run_attempt', 2, 'MISSING')):
                with self.subTest(job['name'], field=field):
                    self.build()
                    self.jobs[1][index][field] = value
                    self.check('required_ci', status)
        self.build()
        self.jobs[1].pop()
        self.check('required_ci', 'FAIL')
        for control, jobs in g.STEPS.items():
            for job, names in jobs.items():
                for name in names:
                    self.build()
                    row = next(j for j in self.jobs[1] if j['name'] == job)
                    step = next(s for s in row['steps'] if s['name'] == name)
                    step['conclusion'] = 'skipped'
                    self.assertEqual(self.gate()['controls'][control]['status'], 'MISSING', name)
                    row['steps'].remove(step)
                    self.assertEqual(self.gate()['controls'][control]['status'], 'MISSING', name)

    def test_security_steps(self):
        self.assertEqual(len(set(g.SECURITY_STEPS)), 9)
        for name in g.SECURITY_STEPS:
            for field, value, status in (('conclusion', 'failure', 'FAIL'), ('conclusion', 'cancelled', 'FAIL'),
                                         ('conclusion', 'skipped', 'MISSING'), ('status', 'in_progress', 'MISSING'),
                                         ('name', 'renamed', 'MISSING')):
                with self.subTest(name, field=field, value=value):
                    self.build()
                    next(s for s in self.jobs[4][0]['steps'] if s['name'] == name)[field] = value
                    self.check('security_tests', status)
            self.build()
            steps = self.jobs[4][0]['steps']
            steps.append(dict(next(s for s in steps if s['name'] == name)))
            self.check('security_tests', 'MISSING')
        for field, value, status in (('name', 'other', 'MISSING'), ('conclusion', 'failure', 'FAIL'),
                                     ('run_attempt', 2, 'MISSING'), ('head_sha', 'c' * 40, 'MISSING')):
            with self.subTest(field=field):
                self.build()
                self.jobs[4][0][field] = value
                self.check('security_tests', status)
        self.build()
        self.jobs[4].append(copy.deepcopy(self.jobs[4][0]))
        self.check('security_tests', 'MISSING')
        self.build()
        del self.runs[3]
        self.check('security_tests', 'MISSING')

    def test_commit_and_image(self):
        self.compare['status'] = 'diverged'
        self.check('git_commit', 'FAIL')
        self.build()
        self.inspect['Config']['Labels']['org.opencontainers.image.revision'] = 'c' * 40
        self.check('git_commit', 'FAIL')
        self.inspect = None
        self.check('git_commit', 'MISSING')
        self.build()
        self.qualification = pack(report=b'{}', evidence=b'{}')
        self.check('immutable_image', 'FAIL')
        self.build()
        with patch.object(self, 'execute', self.execute):
            report = self.gate(commit='c' * 40)
        self.assertNotEqual(report['decision'], 'GO')

    def test_other_image(self):
        other = 'sha256:' + 'c' * 64
        self.real = g.execute
        with patch.object(g, 'execute', side_effect=lambda a, timeout=60: (_ for _ in ()).throw(g.Missing('x'))
                          if a[0] == 'docker' else self.execute(a)), patch.object(g.shutil, 'which', lambda n: n):
            report = g.Gate(self.commit, other, self.dir, repo=self.repo, archive=self.archive,
                            remote_copy=self.remote, now=NOW).evaluate()
        self.assertEqual(report['decision'], 'NO-GO')
        self.assertEqual(report['controls']['immutable_image']['status'], 'FAIL')
        for control in g.SIGNED:
            self.assertEqual(report['controls'][control]['status'], 'FAIL')

    def test_transaction_report(self):
        for name in g.SCENARIOS:
            self.build()
            del self.transaction['scenarios'][name]
            self.check('transaction_qualification', 'MISSING')
            for change in (dict(status='FAIL'), dict(observed=dict(a=2)), dict(observed=dict(a=True))):
                self.build()
                self.transaction['scenarios'][name].update(change)
                self.check('transaction_qualification', 'FAIL')
                if name in g.ROLLBACK:
                    self.check('rollback_capability', 'FAIL')
        for field, value, status in (('git_commit', 'c' * 40, 'FAIL'), ('protected_unchanged', False, 'FAIL'),
                                     ('volume_preserved', False, 'FAIL'), ('status', 'BLOCKED', 'FAIL'),
                                     ('production_authorized', True, 'MISSING'), ('schema_version', True, 'MISSING'),
                                     ('synthetic_attestations', False, 'MISSING')):
            self.build()
            self.transaction[field] = value
            self.check('transaction_qualification', status)
        self.build()
        self.transaction['scenarios']['revoked_authority']['status'] = 'FAIL'
        self.check('transaction_qualification', 'FAIL')

    def test_dependency_audit(self):
        for field, value, status in (('git_commit', 'c' * 40, 'FAIL'), ('vulnerabilities', 1, 'FAIL'),
                                     ('status', 'FAIL', 'FAIL'), ('requirements', {}, 'MISSING'),
                                     ('dependencies', [], 'MISSING'), ('created_at', at(days=9), 'MISSING'),
                                     ('dependencies', [dict(name='other', version='1', vulns=[])], 'MISSING'),
                                     ('dependencies', [dict(name='cryptography', version='50.0.0', vulns=['CVE'])], 'FAIL')):
            self.build()
            self.audit[field] = value
            self.check('dependency_audit', status)

    def test_every_interpreter_is_audited(self):
        self.assertEqual(tuple(g.COVERAGE), ('3.10', '3.12'))
        for version in g.COVERAGE:
            for change, status in ((None, 'MISSING'), (dict(status='FAIL'), 'FAIL'),
                                   (dict(dependencies=[dict(name='cryptography', version='50.0.0', vulns=['CVE'])]),
                                    'FAIL')):
                self.audits = {version: change}
                self.check('dependency_audit', status)
        self.audits = {'3.10': dict(python='3.12.7')}
        self.check('dependency_audit', 'MISSING')
        self.audits = {'3.10': dict(git_commit='c' * 40)}
        self.check('dependency_audit', 'FAIL')
        self.build()
        with patch.object(g, 'COVERAGE', {'3.12': g.COVERAGE['3.12']}):
            self.check('dependency_audit', 'MISSING')
        short = {v: g.COVERAGE['3.10'] for v in g.COVERAGE}
        with patch.object(g, 'COVERAGE', short):
            report = self.check('dependency_audit', 'MISSING')
        self.assertIn('requirements_not_audited', report['controls']['dependency_audit']['reason'])

    def test_artifact_digest(self):
        rows = self.artifacts

        def tampered(run):
            result = rows(run)
            for row in result:
                row['digest'] = 'sha256:' + 'c' * 64
            return result
        with patch.object(self, 'artifacts', tampered):
            report = self.gate()
        self.assertEqual(report['decision'], 'NO-GO')

    def test_offline_never_passes_ci(self):
        data = {p: self.respond(p) for p in (
            'commits/%s?per_page=1' % self.commit, 'compare/%s...main?per_page=1' % self.commit,
            'actions/runs?head_sha=%s&per_page=100&page=1' % self.commit)}
        for i in (1, 2, 3):
            for p in ('actions/runs/%d/attempts/1/jobs', 'actions/runs/%d/artifacts'):
                path = p % i + '?per_page=100&page=1'
                data[path] = self.respond(path)
        report = self.gate(github=g.Offline(json.dumps(data)))
        self.assertEqual((report['decision'], report['ci_provenance']), ('BLOCKED', 'offline_unauthenticated'))
        self.assertFalse([n for n in g.LIVE if report['controls'][n]['status'] == 'PASS'])
        self.assertEqual(report['controls']['unit_tests']['reason'], 'unauthenticated_ci_provenance')

    def test_documents_and_trust_read_from_exact_commit(self):
        for path, control in ((p, 'documentation') for p in g.DOCUMENTS):
            (self.repo / path).rename(self.repo / 'aside')
            self.check(control, 'PASS', 'GO')
            (self.repo / 'aside').rename(self.repo / path)
        self.git('rm', '-q', '--cached', g.DOCUMENTS[0], g.TRUST)
        self.git('commit', '-q', '-m', 'without')
        before, type(self).commit = self.commit, self.git('rev-parse', 'HEAD')
        try:
            self.build()
            self.check('documentation', 'MISSING')
            self.check('local_backup', 'MISSING')
        finally:
            self.git('reset', '-q', before)
            type(self).commit = before


class SmallTests(unittest.TestCase):
    def test_triggers(self):
        for text, expected in (('on:\n  push:\n    branches: [main]\n', True), ('on: [push, pull_request]\n', True),
                               ('on:\n  workflow_dispatch:\n', False), ('name: x\n', True),
                               ('on:\n  push:\n    paths:\n      - a\n', False), ('"on":\n  - push\n', True),
                               ('on:\n  pull_request:\n    paths: [a]\n  push:\n    branches: [main]\n', True)):
            self.assertIs(g.triggers_on_main(text), expected, text)

    def test_cli(self):
        cli = load('rec-release-gate')
        self.assertEqual(cli.EXIT, {'GO': 0, 'NO-GO': 1, 'BLOCKED': 2})
        with tempfile.TemporaryDirectory() as d:
            for decision, code in cli.EXIT.items():
                out = Path(d) / decision
                out.mkdir()
                report = dict(decision=decision, git_commit='c' * 40, image_id=IMAGE, generated_at='', ci_provenance='',
                              passed=0, total=18, controls={n: dict(status='PASS', reason=None) for n in g.CONTROLS})
                args = ['evaluate', '--commit', 'c' * 40, '--image', IMAGE, '--evidence', d, '--output-dir', str(out)]
                with patch.object(g.Gate, 'evaluate', return_value=report), \
                        patch('sys.stdout', SimpleNamespace(buffer=io.BytesIO())):
                    self.assertEqual(cli.main(args), code)
                    self.assertEqual(json.loads((out / 'release-gate.json').read_bytes())['decision'], decision)
                    with self.assertRaises(FileExistsError):
                        cli.main(args)
            for extra in (['--force'], ['--override']):
                with patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit):
                    cli.main(args + extra)

    def test_payload_signature_roundtrip(self):
        cli = load('rec-release-gate')
        key = Ed25519PrivateKey.generate()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / 'r').write_text('{"a":true}')
            cli.main(['payload', '--control', 'supervision', '--commit', 'c' * 40, '--image', IMAGE,
                      '--report', str(d / 'r'), '--output', str(d / 'p')])
            (d / 's').write_bytes(key.sign((d / 'p').read_bytes()))
            cli.main(['assemble', '--payload', str(d / 'p'), '--signature', str(d / 's'), '--output', str(d / 'e')])
            data = json.loads((d / 'e').read_bytes())
            key.public_key().verify(base64.b64decode(data['signature']), g.canonical(data['payload']))

    def test_audit_producer(self):
        audit = load('dependency-audit')

        def run(*args, vulns=(), code=0):
            out = 'pip-audit 2.9.0' if args[0] == '--version' else json.dumps(dict(dependencies=[
                dict(name='a', version='1', vulns=[dict(id=v) for v in vulns])]))
            return SimpleNamespace(stdout=out, returncode=code)
        every = set(audit.COVERAGE['3.12'])

        def call(invoke=run, files=every, python='3.12.1'):
            return audit.audit('c' * 40, invoke, lambda: files, python)
        self.assertEqual(call()['status'], 'PASS')
        report = call(lambda *a: run(*a, vulns=['CVE-1'], code=1))
        self.assertEqual((report['status'], report['vulnerabilities'], report['python']), ('FAIL', 1, '3.12.1'))
        self.assertEqual(call(lambda *a: run(*a, code=1))['status'], 'FAIL')
        self.assertEqual(audit.COVERAGE, g.COVERAGE)
        for version, paths in audit.COVERAGE.items():
            self.assertEqual(set(call(python=version + '.1')['requirements']), set(paths))
        for files in (every | {'deploy/requirements-new.txt'}, every - {'requirements.txt'}):
            with self.assertRaises(ValueError):
                call(files=files)
        with self.assertRaises(KeyError):
            call(python='3.13.0')
        with self.assertRaises(ValueError):
            call(lambda *a: SimpleNamespace(stdout='2.9.0' if a[0] == '--version' else '', returncode=1))


del GateCase

if __name__ == '__main__':
    unittest.main()
