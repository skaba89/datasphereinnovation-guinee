"""Read-only consolidated REC release gate; a GO is never an activation permit.

CI facts come live from the GitHub API, trust pins from the evaluated commit,
host evidence from signed envelopes. Anything unverifiable is MISSING.
"""
import base64
import binascii
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import stat
import subprocess
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rec_ci_run_verification import JOBS, REPOSITORY

PURPOSE = 'DSIG-REC-RELEASE-EVIDENCE-V1'
TRUST = 'deploy/rec-release-trust.json'
CI = '.github/workflows/ci.yml'
TRANSACTION = '.github/workflows/rec-transaction.yml'
AUDIT = '.github/workflows/dependency-audit.yml'
CMS = '.github/workflows/cms.yml'
CONTROLS = ('git_commit', 'immutable_image', 'required_ci', 'unit_tests', 'integration_tests',
            'browser_tests', 'security_tests', 'dependency_audit', 'transaction_qualification',
            'rollback_capability', 'local_backup', 'remote_backup', 'independent_restore',
            'data_compatibility', 'business_validation', 'authorization_readiness', 'supervision',
            'documentation')
LIVE = ('git_commit', 'immutable_image', 'required_ci', 'unit_tests', 'integration_tests', 'browser_tests',
        'security_tests', 'dependency_audit', 'transaction_qualification', 'rollback_capability',
        'business_validation')
SIGNED = dict(local_backup='operational', remote_backup='operational', independent_restore='operational',
              business_validation='business', authorization_readiness='operational', supervision='operational')
MAX_AGE = dict(local_backup=timedelta(hours=24), remote_backup=timedelta(hours=24),
               independent_restore=timedelta(hours=24), business_validation=timedelta(days=7),
               authorization_readiness=timedelta(hours=24), supervision=timedelta(hours=1))
CI_AGE = timedelta(days=30)
AUDIT_AGE = timedelta(days=8)
SCENARIOS = ('nominal', 'wrong_image', 'invalid_signature', 'expired_signature', 'replay', 'lock_busy',
             'concurrent_change', 'docker_timeout', 'failed_container', 'readiness_failure',
             'business_failure', 'backup_failure', 'restore_failure', 'interrupt_before_replace',
             'interrupt_after_replace', 'interrupt_after_pointer', 'interrupt_before_close',
             'rollback_success', 'rollback_blocked', 'restart_after_interrupt')
ROLLBACK = ('readiness_failure', 'interrupt_after_replace', 'interrupt_after_pointer',
            'rollback_success', 'rollback_blocked', 'restart_after_interrupt')
STEPS = dict(
    unit_tests={'regression (3.10)': ('Python regression tests',), 'regression (3.12)': ('Python regression tests',)},
    integration_tests={'docker-smoke': (
        'Validate actual resolved PROD topology and isolated secrets',
        'Qualify protected Docker inventories in disposable runner', 'Qualify synthetic image import roundtrip',
        'Qualify consolidated REC workload in real isolated Docker', 'Qualify host-to-container signed handoff',
        'Qualify persistent volume across Docker replacement',
        'Verify Docker backup source and restored synthetic record', 'Verify deployed commit content',
        'Verify isolated candidate regression suite'),
        'public-docker-smoke': ('Test isolated static container', 'Test isolated PROD contact service image')},
    browser_tests={'browser-acceptance': ('Browser acceptance tests', 'Public theme editor browser tests',
                                          'Public media editor browser tests')},
    security_tests={'docker-smoke': ('Verify application image content in isolated sandbox',
                                     'Qualify consolidated REC workload in real isolated Docker')})
SECURITY_STEPS = tuple('cms-%s' % n for n in (
    'auth-http', 'csrf', 'http-security', 'login-throttle', 'password-contract', 'request-authorization',
    'session-contract', 'totp', 'real-tls'))
# Interpreter -> requirement files; both reports are mandatory.
COVERAGE = {'3.10': ('requirements.txt', 'requirements-dev.txt'),
            '3.12': ('requirements.txt', 'requirements-dev.txt', 'scripts/requirements-public-media.txt')}
DOCUMENTS = ('docs/RELEASE_GATE.md', 'docs/DEPLOYMENT_RUNBOOK.md', 'docs/ROLLBACK_RUNBOOK.md',
             'docs/REC_AUTHORITIES.md', 'REC_AUTHORITY_HANDOFF.md', 'OPERATIONS.md', 'SECURITY.md')
RESTORE_CHECKS = frozenset((
    'independent_files', 'download_receipt', 'archive_match', 'decrypted', 'timestamps', 'sqlite_integrity',
    'foreign_keys', 'schema_equal', 'row_counts_equal', 'row_content_equal', 'documents', 'mfa_secrets',
    'native_restore', 'application_start', 'release_roundtrip', 'objectives', 'inputs_stable', 'temporary_cleaned'))
COMPATIBILITY = ('sqlite_integrity', 'foreign_keys', 'schema_equal', 'row_content_equal', 'native_restore',
                 'application_start', 'release_roundtrip')
HEALTH = {'sqlite_quick_check', 'monitor_freshness', 'monitor_checks', 'pending_age', 'queue_capacity',
          'b2_local_scheduled_proof'}
LIMIT = 4 * 1024 * 1024
SHA = r'[0-9a-f]{40}'
HASH = r'[0-9a-f]{64}'
IMAGE = r'sha256:[0-9a-f]{64}'


class Missing(Exception):
    pass


class Failed(Exception):
    pass


def have(condition, reason):
    if not condition:
        raise Missing(reason)


def hold(condition, reason):
    if not condition:
        raise Failed(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def match(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                      allow_nan=False).encode('ascii')


def decode(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError('duplicate JSON key')
        return result

    def constant(_):
        raise ValueError('non finite number')
    return json.loads(raw, object_pairs_hook=unique, parse_constant=constant)


def fresh(value, age, now):
    have(match(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', value), 'timestamp_format')
    stamp = datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    have(stamp <= now + timedelta(minutes=2), 'timestamp_in_future')
    have(now - stamp <= age, 'stale_evidence')


def execute(args, timeout=60):
    env = {k: v for k, v in os.environ.items() if k not in ('GH_HOST', 'GH_REPO', 'GH_DEBUG', 'DOCKER_HOST',
                                                            'DOCKER_CONTEXT') and not k.startswith('GIT_')}
    try:
        run = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=timeout, check=True, env=env)
    except (OSError, subprocess.SubprocessError):
        raise Missing('command_failed_' + Path(args[0]).stem) from None
    have(len(run.stdout) <= LIMIT, 'response_too_large')
    return run.stdout


class GitHub:
    live = True
    provenance = 'github_api_live'

    def raw(self, path):
        gh = shutil.which('gh')
        have(gh, 'gh_absent')
        return execute([gh, 'api', '--hostname', 'github.com', '--method', 'GET', '-H',
                        'X-GitHub-Api-Version: 2022-11-28', 'repos/' + REPOSITORY + '/' + path])

    def get(self, path):
        data = decode(self.raw(path))
        have(type(data) is dict, 'api_response')
        return data

    def pages(self, path, key):
        rows, total = [], None
        for page in range(1, 51):
            data = self.get(path + ('&' if '?' in path else '?') + 'per_page=100&page=%d' % page)
            chunk, count = data.get(key), data.get('total_count')
            have(type(count) is int and count >= 0 and type(chunk) is list, 'api_page')
            have(total in (None, count), 'api_total_changed')
            total = count
            rows += chunk
            if len(rows) >= total or not chunk:
                break
        have(len(rows) == total, 'api_pages_truncated')
        have(all(type(r) is dict and type(r.get('id')) is int and r['id'] > 0 for r in rows)
             and len({r['id'] for r in rows}) == len(rows), 'api_rows')
        return rows


class Offline(GitHub):
    """Previously downloaded responses, keyed by path: never sufficient for PASS."""
    live = False
    provenance = 'offline_unauthenticated'

    def __init__(self, raw):
        self.data = decode(raw)
        if type(self.data) is not dict:
            raise ValueError('offline CI document')

    def raw(self, path):
        have(path in self.data, 'offline_response_absent')
        return canonical(self.data[path])


def git(repo, *args):
    return execute(['git', '--no-replace-objects', '-C', str(repo), *args])


def blob(repo, commit, path):
    row = git(repo, 'ls-tree', commit, '--', path).decode().strip()
    have(row, 'absent_from_commit:' + path)
    mode, kind, oid = row.split('\t')[0].split()
    have(mode in ('100644', '100755') and kind == 'blob' and row.split('\t')[1] == path, 'git_entry:' + path)
    raw = git(repo, 'cat-file', 'blob', oid)
    have(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == oid, 'git_blob:' + path)
    return raw


def triggers_on_main(text):
    """False only when a push to main is clearly not guaranteed to run the workflow."""
    lines = [line.split(' #')[0].rstrip() for line in text.replace('\r', '').split('\n')]
    lines = [line for line in lines if line and not line.lstrip().startswith('#')]
    start = [i for i, line in enumerate(lines) if re.match(r'''["']?on["']?:''', line)]
    if len(start) != 1:
        return True
    head = lines[start[0]].split(':', 1)[1].strip()
    if head:
        return '{' in head or bool(re.search(r'\bpush\b', head))
    block = []
    for line in lines[start[0] + 1:]:
        if not line.startswith(' '):
            break
        block.append(line)
    if not block:
        return True
    indent = len(block[0]) - len(block[0].lstrip())
    inside, found, body = False, False, ''
    for line in block:
        if len(line) - len(line.lstrip()) == indent:
            inside = bool(re.match(r'''(- )?["']?push\b''', line.strip()))
            found = found or inside
        if inside:
            body += line.strip() + '\n'
    return found and not re.search(r'\bpaths(-ignore)?["\']?:', body)


def zip_member(raw, name):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        have(len(infos) == 1 and infos[0].filename == infos[0].orig_filename == name
             and not infos[0].flag_bits & 1 and 0 < infos[0].file_size <= LIMIT, 'artifact_members')
        with archive.open(infos[0]) as stream:
            data = stream.read(LIMIT + 1)
    have(len(data) == infos[0].file_size, 'artifact_member_size')
    return data


def read_file(path, limit=LIMIT):
    try:
        info = os.lstat(path)
        have(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit, 'unsafe_file')
        with os.fdopen(os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)),
                       'rb') as stream:
            raw = stream.read(limit + 1)
    except OSError:
        raise Missing('file_absent:' + Path(path).name) from None
    have(len(raw) == info.st_size, 'file_changed')
    return raw


def hash_file(path):
    have(path, 'archive_path_not_given')
    try:
        info = os.lstat(path)
        have(stat.S_ISREG(info.st_mode) and info.st_size > 0, 'unsafe_archive')
        h = hashlib.sha256()
        with open(path, 'rb') as stream:
            for chunk in iter(lambda: stream.read(1 << 20), b''):
                h.update(chunk)
        after = os.lstat(path)
    except OSError:
        raise Missing('archive_absent') from None
    have((info.st_ino, info.st_size, info.st_mtime_ns) == (after.st_ino, after.st_size, after.st_mtime_ns),
         'archive_changed')
    return h.hexdigest(), info


def build_payload(control, commit, image, report, observed_at):
    return dict(schema_version=1, purpose=PURPOSE, environment='REC', control=control, git_commit=commit,
                image_id=image, observed_at=observed_at, report_sha256=sha(canonical(report)), report=report,
                production_authorized=False)


class Gate:
    def __init__(self, commit, image, evidence, *, repo, github=None, archive=None, remote_copy=None, now=None):
        if not match(SHA, commit) or not match(IMAGE, image):
            raise ValueError('exact commit and image required')
        self.commit, self.image, self.evidence, self.repo = commit, image, Path(evidence), repo
        self.github = github or GitHub()
        self.archive, self.remote_copy = archive, remote_copy
        self.now = now or datetime.now(timezone.utc)
        self.cache = {}

    def once(self, name, call):
        if name not in self.cache:
            try:
                self.cache[name] = (call(), None)
            except Exception as error:
                self.cache[name] = (None, error)
        value, error = self.cache[name]
        if error:
            raise error
        return value

    def runs(self):
        return self.once('runs', lambda: self.github.pages('actions/runs?head_sha=' + self.commit, 'workflow_runs'))

    def check_run(self, run, age=CI_AGE):
        have(run['head_sha'] == self.commit and run['head_branch'] == 'main'
             and run['repository']['full_name'] == run['head_repository']['full_name'] == REPOSITORY,
             'run_identity:' + run['path'])
        have(run['status'] == 'completed', 'run_not_completed:' + run['path'])
        result = 'run_%s:%s' % (run['conclusion'], run['path'])
        hold(run['conclusion'] in ('success', 'skipped', 'neutral'), result)
        have(run['conclusion'] == 'success', result)
        fresh(run['updated_at'], age, self.now)

    def run_of(self, path, events=('push',), age=CI_AGE):
        rows = [r for r in self.runs() if r['path'] == path and r['event'] in events]
        have(rows, 'run_absent:' + path)
        have(len(events) > 1 or len(rows) == 1, 'run_ambiguous:' + path)
        run = max(rows, key=lambda r: (r['updated_at'], r['id']))
        self.check_run(run, age)
        return run

    def jobs(self, run):
        rows = self.once('jobs%d' % run['id'], lambda: self.github.pages(
            'actions/runs/%d/attempts/%d/jobs' % (run['id'], run['run_attempt']), 'jobs'))
        have(rows, 'jobs_absent')
        for job in rows:
            have(job['run_id'] == run['id'] and job['head_sha'] == self.commit
                 and job['run_attempt'] == run['run_attempt'], 'job_identity')
            have(job['status'] == 'completed', 'job_not_completed:' + job['name'])
            hold(job['conclusion'] in ('success', 'skipped'), 'job_failed:' + job['name'])
            have(job['conclusion'] == 'success', 'job_skipped:' + job['name'])
        return rows

    def artifact(self, run, name):
        rows = self.once('artifacts%d' % run['id'], lambda: self.github.pages(
            'actions/runs/%d/artifacts' % run['id'], 'artifacts'))
        rows = [a for a in rows if a['name'] == name]
        have(len(rows) == 1, 'artifact_absent:' + name)
        item = rows[0]
        have(item['expired'] is False and match(IMAGE, item['digest'])
             and item['workflow_run']['id'] == run['id'] and item['workflow_run']['head_sha'] == self.commit,
             'artifact_identity:' + name)
        return item

    def download(self, item):
        def call():
            raw = self.github.raw('actions/artifacts/%d/zip' % item['id'])
            hold(hmac.compare_digest('sha256:' + sha(raw), item['digest']), 'artifact_digest')
            return raw
        return self.once('zip%d' % item['id'], call)

    def ci(self):
        def call():
            from rec_ci_run_verification import verify
            run = self.run_of(CI)
            jobs = self.jobs(run)
            hold(len(jobs) == 5 and {j['name'] for j in jobs} == JOBS, 'ci_jobs_not_exact')
            item = self.artifact(run, 'dsig-rec-qualification-%d-%d' % (run['id'], run['run_attempt']))
            policy = verify(run, dict(total_count=len(jobs), jobs=jobs), item, commit=self.commit,
                            run_id=run['id'], attempt=run['run_attempt'])
            have(policy['status'] == 'PASS', 'ci_policy')
            return run, jobs, item
        return self.once('ci', call)

    def qualification(self):
        def call():
            from rec_ci_archive_verification import verify_archive
            run, _, item = self.ci()
            proof = verify_archive(self.download(item), expected_digest=item['digest'],
                                   expected_size=item['size_in_bytes'], commit=self.commit,
                                   run_id=run['id'], attempt=run['run_attempt'])
            hold(proof['status'] == 'PASS', 'qualification_artifact_rejected')
            return proof
        return self.once('qualification', call)

    def steps(self, control):
        jobs = {j['name']: j for j in self.ci()[1]}
        for job, names in STEPS[control].items():
            for name in names:
                self.step(jobs[job], name)

    def step(self, job, name):
        found = [s for s in job['steps'] if s['name'] == name]
        have(len(found) == 1 and found[0]['status'] == 'completed', 'step_absent:' + name)
        hold(found[0]['conclusion'] in ('success', 'skipped'), 'step_failed:' + name)
        have(found[0]['conclusion'] == 'success', 'step_skipped:' + name)

    def git_commit(self):
        have(self.github.get('commits/' + self.commit + '?per_page=1')['sha'] == self.commit, 'commit_unknown')
        data = self.github.get('compare/%s...main?per_page=1' % self.commit)
        have(data['base_commit']['sha'] == self.commit, 'comparison_identity')
        hold(data['status'] in ('identical', 'ahead'), 'commit_not_on_main')
        have(git(self.repo, 'rev-parse', '--verify', self.commit + '^{commit}').decode().strip() == self.commit,
             'commit_not_local')
        docker = shutil.which('docker')
        have(docker, 'docker_absent')
        try:
            rows = decode(execute([docker, 'image', 'inspect', self.image]))
        except Missing:
            raise Missing('image_not_inspectable_locally') from None
        have(type(rows) is list and len(rows) == 1, 'image_inspection')
        hold(rows[0]['Id'] == self.image, 'image_id_differs')
        labels = rows[0]['Config'].get('Labels') or {}
        hold(labels.get('org.opencontainers.image.revision') == self.commit, 'image_revision_differs')
        hold(labels.get('com.dsig.image.role') != 'test-only' and rows[0]['Config']['User'] == '10001:10001',
             'image_configuration')

    def immutable_image(self):
        from rec_image_artifact_metadata import review
        proof = self.qualification()
        hold(proof['ci_image_id'] == self.image, 'image_differs_from_ci:' + proof['ci_image_id'])
        run, jobs, item = self.ci()
        image = self.artifact(run, 'dsig-rec-image-%d-%d' % (run['id'], run['run_attempt']))
        have(review(run, dict(total_count=len(jobs), jobs=jobs), item, image, commit=self.commit,
                    run_id=run['id'], attempt=run['run_attempt'])['status'] == 'PASS', 'image_artifact')
        return dict(ci_run_id=run['id'], report_sha256=proof['report_sha256'])

    def required_ci(self):
        runs, problems = self.runs(), []
        for run in runs:
            try:
                self.check_run(run)
            except Missing as error:
                problems.append(error)
        self.ci()
        tree = git(self.repo, 'ls-tree', '-r', '--name-only', self.commit, '--', '.github/workflows').decode()
        required = {p for p in tree.split('\n') if re.search(r'\.ya?ml$', p)
                    and triggers_on_main(blob(self.repo, self.commit, p).decode())}
        absent = {CI, TRANSACTION, AUDIT, CMS} - required
        have(not absent, 'mandatory_workflow_absent:' + ','.join(sorted(absent)))
        absent = required - {r['path'] for r in runs if r['event'] == 'push'}
        have(not absent, 'run_absent:' + ','.join(sorted(absent)))
        if problems:
            raise problems[0]
        return dict(workflows=len(required), runs=len(runs))

    def unit_tests(self):
        self.steps('unit_tests')

    def integration_tests(self):
        self.steps('integration_tests')

    def browser_tests(self):
        self.steps('browser_tests')

    def security_tests(self):
        self.steps('security_tests')
        rows = self.jobs(self.run_of(CMS))
        have(len(rows) == 1 and rows[0]['name'] == 'qualification', 'cms_jobs_not_exact')
        for name in SECURITY_STEPS:
            self.step(rows[0], name)
        return dict(report_sha256=self.qualification()['report_sha256'])

    def dependency_audit(self):
        run = self.run_of(AUDIT, ('push', 'schedule'), AUDIT_AGE)
        self.jobs(run)
        have(set(COVERAGE) == set(re.findall(r'regression \((\d+\.\d+)\)', ' '.join(JOBS))), 'audit_matrix')
        tree = git(self.repo, 'ls-tree', '-r', '--name-only', self.commit).decode().splitlines()
        tracked = {p for p in tree if re.fullmatch(r'(.*/)?requirements[^/]*\.txt', p)}
        uncovered = tracked - {p for paths in COVERAGE.values() for p in paths}
        have(not uncovered, 'requirements_not_audited:' + ','.join(sorted(uncovered)))
        return {version: self.audited(run, version) for version in sorted(COVERAGE)}

    def audited(self, run, version):
        item = self.artifact(run, 'dependency-audit-%d-%d-py%s' % (run['id'], run['run_attempt'], version))
        raw = zip_member(self.download(item), 'dependency-audit.json')
        report = decode(raw)
        have(type(report) is dict and set(report) == {
            'schema_version', 'scope', 'git_commit', 'tool', 'tool_version', 'python', 'platform', 'requirements', 'dependencies',
            'vulnerabilities', 'status', 'created_at', 'production_authorized'}
             and type(report['schema_version']) is int and report['schema_version'] == 1
             and report['scope'] == 'rec_dependency_audit' and report['tool'] == 'pip-audit'
             and type(report['vulnerabilities']) is int and report['production_authorized'] is False, 'audit_schema')
        hold(report['git_commit'] == self.commit, 'audit_other_commit')
        have(match(re.escape(version) + r'\.\d+', report['python']), 'audit_interpreter:' + version)
        fresh(report['created_at'], AUDIT_AGE, self.now)
        files = {p: blob(self.repo, self.commit, p) for p in COVERAGE[version]}
        have(report['requirements'] == {p: sha(b) for p, b in files.items()}, 'audit_requirements')
        rows = report['dependencies']
        have(type(rows) is list and rows and all(set(r) == {'name', 'version', 'vulns'} and r['version']
             and type(r['vulns']) is list for r in rows), 'audit_dependencies')
        audited = {(r['name'].lower(), r['version']) for r in rows}
        pinned = {(n.lower(), v) for b in files.values()
                  for n, v in re.findall(r'(?m)^([A-Za-z0-9_.-]+)==([^\s;]+)', b.decode())}
        have(pinned and pinned <= audited, 'audit_incomplete')
        hold(sum(len(r['vulns']) for r in rows) == report['vulnerabilities'] == 0 and report['status'] == 'PASS',
             'vulnerable_dependency')
        return dict(sha256=sha(raw), python=report['python'], dependencies=len(rows))

    def transaction(self):
        def call():
            run = self.run_of(TRANSACTION)
            self.jobs(run)
            item = self.artifact(run, 'rec-transaction-qualification-%d-%d' % (run['id'], run['run_attempt']))
            raw = zip_member(self.download(item), 'rec-transaction-qualification.json')
            report = decode(raw)
            have(type(report) is dict and set(report) == {
                'schema_version', 'git_commit', 'scope', 'docker_version', 'scenarios', 'protected_unchanged',
                'volume_preserved', 'synthetic_attestations', 'status', 'production_authorized'}
                 and type(report['schema_version']) is int and report['schema_version'] == 1
                 and report['scope'] == 'rec_transaction_real_docker' and report['synthetic_attestations'] is True
                 and report['production_authorized'] is False and type(report['scenarios']) is dict,
                 'transaction_schema')
            hold(report['git_commit'] == self.commit, 'transaction_other_commit')
            absent = [n for n in SCENARIOS if n not in report['scenarios']]
            have(not absent, 'scenarios_absent:' + ','.join(absent))
            return report, sha(raw)
        return self.once('transaction', call)

    def scenarios(self, names):
        report, proof = self.transaction()
        for name in names:
            row = report['scenarios'][name]
            have(type(row) is dict and {'status', 'expected', 'observed'} <= set(row)
                 and type(row['expected']) is dict and row['expected'], 'scenario_schema:' + name)
            hold(row['status'] == 'PASS' and canonical(row['expected']) == canonical(row['observed']),
                 'scenario_failed:' + name)
        hold(report['protected_unchanged'] is True and report['volume_preserved'] is True,
             'transaction_side_effect')
        return dict(sha256=proof, scenarios=len(names))

    def transaction_qualification(self):
        report, _ = self.transaction()
        result = self.scenarios(report['scenarios'])
        hold(report['status'] == 'PASS', 'transaction_failed')
        return result

    def rollback_capability(self):
        return self.scenarios(ROLLBACK)

    def trust(self):
        def call():
            data = decode(blob(self.repo, self.commit, TRUST))
            have(type(data) is dict and set(data) == {'schema_version', 'environment', 'rehearsal_pin',
                                                      'operational_pin', 'business_pin'}
                 and type(data['schema_version']) is int and data['schema_version'] == 1
                 and data['environment'] == 'REC', 'trust_schema')
            pins = {k: data[k + '_pin'] for k in ('rehearsal', 'operational', 'business')}
            have(all(match(HASH, p) for p in pins.values()) and len(set(pins.values())) == 3, 'trust_pins')
            return pins
        return self.once('trust', call)

    def keys(self):
        def call():
            pins = self.trust()
            files = dict(rehearsal='rec-authority-public.raw', operational='rec-operational-public.raw',
                         business='rec-business-public.raw')
            keys = {role: read_file(self.evidence / name, 32) for role, name in files.items()}
            for role, key in keys.items():
                hold(hmac.compare_digest(sha(key), pins[role]), 'authority_mismatch:' + role)
            return keys
        return self.once('keys', call)

    def revocations(self):
        def call():
            from rec_authority_revocation import parse, revoked
            records = parse(read_file(self.evidence / 'rec-authority-revocations.jsonl'))
            hold(not set(self.trust().values()) & revoked(records), 'authority_revoked')
            return records[-1]['hash']
        return self.once('revocations', call)

    def signed(self, control):
        raw = read_file(self.evidence / (control + '.json'))
        data = decode(raw)
        have(type(data) is dict and set(data) == {'payload', 'signature'}, 'evidence_not_signed')
        p = data['payload']
        have(type(p) is dict and set(p) == set(build_payload('', '', '', {}, ''))
             and type(p['report']) is dict, 'evidence_schema')
        have(type(p['schema_version']) is int and p['schema_version'] == 1 and p['purpose'] == PURPOSE
             and p['environment'] == 'REC' and p['control'] == control, 'evidence_identity')
        hold(p['git_commit'] == self.commit, 'evidence_other_commit')
        hold(p['image_id'] == self.image, 'evidence_other_image')
        hold(p['production_authorized'] is False, 'evidence_production_flag')
        hold(p['report_sha256'] == sha(canonical(p['report'])), 'evidence_digest')
        fresh(p['observed_at'], MAX_AGE[control], self.now)
        key = self.keys()[SIGNED[control]]
        self.revocations()
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        try:
            Ed25519PublicKey.from_public_bytes(key).verify(
                base64.b64decode(data['signature'], validate=True), canonical(p))
        except (InvalidSignature, binascii.Error, ValueError, TypeError):
            raise Failed('evidence_signature') from None
        return p['report'], dict(sha256=sha(raw), observed_at=p['observed_at'], signer=SIGNED[control])

    def local_backup(self):
        def call():
            report, facts = self.signed('local_backup')
            have(set(report) == {'archive', 'archive_sha256', 'archive_size', 'encrypted', 'created_at',
                                 'production_authorized'} and match(HASH, report['archive_sha256']), 'backup_schema')
            fresh(report['created_at'], MAX_AGE['local_backup'], self.now)
            actual, info = hash_file(self.archive)
            hold(report['encrypted'] is True and report['production_authorized'] is False
                 and actual == report['archive_sha256'] and report['archive_size'] == info.st_size
                 and Path(self.archive).name == report['archive'], 'archive_differs')
            return dict(facts, archive_sha256=actual)
        return self.once('local_backup', call)

    def remote_backup(self):
        from rec_transaction_journal import digest
        report, facts = self.signed('remote_backup')
        have(set(report) == {'schema_version', 'scope', 'archive', 'object', 'sha256', 'size', 'started_at',
                             'duration_seconds', 'production_authorized', 'receipt_sha256'}
             and type(report['schema_version']) is int and report['schema_version'] == 1
             and report['scope'] == 'rec_b2_independent_download', 'receipt_schema')
        hold(report['receipt_sha256'] == digest({k: v for k, v in report.items() if k != 'receipt_sha256'}),
             'receipt_digest')
        fresh(report['started_at'], MAX_AGE['remote_backup'], self.now)
        local = self.local_backup()['archive_sha256']
        actual, info = hash_file(self.remote_copy)
        hold(not os.path.samefile(self.archive, self.remote_copy), 'same_file')
        hold(report['production_authorized'] is False and report['object'].endswith('/' + report['archive'])
             and report['archive'] == Path(self.archive).name and actual == report['sha256'] == local
             and report['size'] == info.st_size, 'remote_differs')
        return dict(facts, archive_sha256=actual)

    def restore(self):
        def call():
            from rec_transaction_journal import digest
            report, facts = self.signed('independent_restore')
            have({'schema_version', 'scope', 'status', 'archive_sha256', 'remote_archive_sha256', 'created_at',
                  'rpo_seconds', 'rto_seconds', 'checks', 'evidence_sha256', 'production_authorized', 'releases',
                  'differences'} <= set(report) and type(report['schema_version']) is int
                 and report['schema_version'] == 1 and report['scope'] == 'rec_independent_restore'
                 and type(report['checks']) is dict and set(report['checks']) == RESTORE_CHECKS, 'restore_schema')
            hold(report['evidence_sha256'] == digest({k: v for k, v in report.items() if k != 'evidence_sha256'}),
                 'restore_digest')
            fresh(report['created_at'], MAX_AGE['independent_restore'], self.now)
            local = self.local_backup()['archive_sha256']
            hold(report['archive_sha256'] == report['remote_archive_sha256'] == local, 'restore_other_archive')
            hold(report['production_authorized'] is False, 'restore_production_flag')
            return report, facts
        return self.once('restore', call)

    def independent_restore(self):
        report, facts = self.restore()
        hold(report['status'] == 'PASS' and all(v is True for v in report['checks'].values())
             and report['differences'] == [], 'restore_failed')
        have(all(type(report[k]) in (int, float) and report[k] >= 0 for k in ('rpo_seconds', 'rto_seconds')),
             'restore_objectives')
        return dict(facts, rpo_seconds=report['rpo_seconds'], rto_seconds=report['rto_seconds'])

    def data_compatibility(self):
        report, facts = self.restore()
        hold(all(report['checks'][k] is True for k in COMPATIBILITY) and report['differences'] == [],
             'incompatible_data')
        names = [r['release'] for r in report['releases']]
        have(len(names) >= 2 and len(set(names)) == len(names), 'two_releases_required')
        have(self.image in names, 'candidate_not_started_on_restored_data')
        return facts

    def business_validation(self):
        from rec_business_evidence import CHECKS
        report, facts = self.signed('business_validation')
        have(set(report) == {'scope', 'status', 'isolated', 'synthetic_data', 'qualification_report_sha256',
                             'checks', 'production_authorized'}
             and report['scope'] == 'rec_business_acceptance_isolated' and type(report['checks']) is dict
             and set(report['checks']) == CHECKS, 'business_schema')
        hold(report['status'] == 'PASS' and report['isolated'] is True and report['synthetic_data'] is True
             and report['production_authorized'] is False and all(v is True for v in report['checks'].values()),
             'business_rejected')
        hold(report['qualification_report_sha256'] == self.qualification()['report_sha256'],
             'business_other_qualification')
        return facts

    def authorization_readiness(self):
        report, facts = self.signed('authorization_readiness')
        have(set(report) == {'scope', 'revocation_head', 'operational_ledger_ready', 'rehearsal_ledger_ready',
                             'private_keys_offline', 'production_authorized'}
             and report['scope'] == 'rec_authorization_readiness', 'readiness_schema')
        hold(report['revocation_head'] == self.revocations(), 'revocation_head_differs')
        hold(all(report[k] is True for k in ('operational_ledger_ready', 'rehearsal_ledger_ready',
             'private_keys_offline')) and report['production_authorized'] is False, 'authorization_not_ready')
        return facts

    def supervision(self):
        from rec_monitor_readiness_summary import summarize
        report, facts = self.signed('supervision')
        have(set(report) == {'monitor', 'health'} and type(report['health']) is dict
             and type(report['health'].get('checks')) is dict, 'supervision_schema')
        hold(summarize(report['monitor'])['status'] == 'PASS', 'monitor_not_pass')
        health = report['health']
        hold(health.get('environment') == 'REC' and health.get('status') == 'PASS'
             and health.get('production_authorized') is False and set(health['checks']) == HEALTH
             and all(v == 'PASS' for v in health['checks'].values()), 'health_not_pass')
        return facts

    def documentation(self):
        result = {}
        for path in DOCUMENTS:
            raw = blob(self.repo, self.commit, path)
            have(len(raw) >= 200 and raw.lstrip().startswith(b'#'), 'document_empty:' + path)
            result[path] = sha(raw)
        return result

    def evaluate(self):
        controls = {}
        for name in CONTROLS:
            try:
                facts = getattr(self, name)()
                have(self.github.live is True or name not in LIVE, 'unauthenticated_ci_provenance')
                controls[name] = dict(status='PASS', reason=None, facts=facts or {})
            except Failed as error:
                controls[name] = dict(status='FAIL', reason=str(error), facts={})
            except Missing as error:
                controls[name] = dict(status='MISSING', reason=str(error), facts={})
            except Exception as error:
                controls[name] = dict(status='MISSING', reason='unverifiable_' + type(error).__name__, facts={})
        if any(controls[n]['status'] == 'PASS' for n in LIVE):
            try:
                again = self.github.pages('actions/runs?head_sha=' + self.commit, 'workflow_runs')
                key = ('id', 'run_attempt', 'status', 'conclusion')
                same = {r['id']: [r[k] for k in key] for r in again} == {
                    r['id']: [r[k] for k in key] for r in self.runs()}
            except Exception:
                same = False
            for name in LIVE:
                if not same and controls[name]['status'] == 'PASS':
                    controls[name] = dict(status='MISSING', reason='ci_changed_during_review', facts={})
        report = dict(schema_version=1, scope='rec_release_gate', decision=decide(controls), git_commit=self.commit,
                      image_id=self.image, generated_at=self.now.strftime('%Y-%m-%dT%H:%M:%SZ'),
                      ci_provenance=self.github.provenance,
                      passed=sum(c['status'] == 'PASS' for c in controls.values()), total=len(CONTROLS),
                      controls=controls, operational_permit=False, production_authorized=False,
                      startup_authorized=False, activation_executed=False)
        report['report_sha256'] = sha(canonical(report))
        return report


def decide(controls):
    if any(c['status'] == 'FAIL' for c in controls.values()):
        return 'NO-GO'
    return 'GO' if set(controls) == set(CONTROLS) and all(
        c['status'] == 'PASS' for c in controls.values()) else 'BLOCKED'


def markdown(report):
    rows = ['# Release Gate REC : ' + report['decision'], '', '- Commit : `%s`' % report['git_commit'],
            '- Image : `%s`' % report['image_id'], '- Date : ' + report['generated_at'],
            '- Provenance CI : ' + report['ci_provenance'],
            '- Contrôles PASS : %d / %d' % (report['passed'], report['total']),
            '- Autorisation PROD : non ; activation : non', '', '| Contrôle | Statut | Motif |', '| --- | --- | --- |']
    rows += ['| %s | %s | %s |' % (n, report['controls'][n]['status'],
             str(report['controls'][n]['reason'] or '').replace('|', '/')) for n in CONTROLS]
    return '\n'.join(rows) + '\n'
