"""Admit a CI-built candidate on REC: load, prove, verify, qualify, register INACTIVE.

Five explicit phases. Every produced file is create-only and derived from something
that ran. Nothing here writes active.json or the installed compose file, touches an
existing container or the REC volume, or authorises an activation.
"""
import contextlib
import ctypes
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import operations
import rec_historical_image_inventory as images
import rec_registry_cli
from rec_backup_receipt_generation import read_archive
from rec_consolidated_qualification import BUSINESS_KEYS
from rec_docker_tar_policy import inspect as inspect_tar
from rec_image_archive_preload import LIMIT, identity, verify as preload
from rec_inactive_candidate_plan import review as inactive_plan
from rec_isolated_docker_lifecycle import exact_result, execute, inventory
from rec_live_preflight import DOCKER, command
from rec_operational_local_image_review import review as local_image
from rec_promotion_plan import REQUIRED, plan
from rec_registry_reader import Registry, checked_dir, decode, read_private, sha
from rec_transaction_journal import Journal, canonical, digest
from scripts import pra_restore

SHA = r'[0-9a-f]{40}'
IMAGE = r'sha256:[0-9a-f]{64}'
NAMES = ('qualification-consolidated.json', 'ci-proof.json', 'image-verification.json')
LOAD = 'image-load.json'
FLAGS = dict(activation_authorized=False, activation_executed=False,
             startup_authorized=False, production_authorized=False)
CLOSED = dict(activation_authorized=False, production_authorized=False, startup_authorized=False)
TAR_CHECKS = {'members', 'manifest', 'config', 'layers', 'oci_index'}
IMAGE_CHECKS = dict.fromkeys(('source_manifest', 'immutable_reference', 'image_identity',
                              'content_matches', 'revision'), 'PASS')
REPORT_KEYS = {'sqlite_integrity', 'foreign_keys', 'health', 'ready'}
ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, StopIteration, EOFError,
          OverflowError, subprocess.SubprocessError)


class Blocked(ValueError):
    """The message is a fixed code, safe to print."""


def need(condition, code):
    if not condition:
        raise Blocked(code)


@dataclass(frozen=True)
class Paths:
    registry: Path = rec_registry_cli.REGISTRY
    lock: Path = rec_registry_cli.LOCK
    evidence: Path = rec_registry_cli.EVIDENCE
    # Outside the registry (its inventory refuses unknown entries), same filesystem.
    staging: Path = Path('/etc/dsig-rec/admission')


def blocked(phase, error):
    reason = str(error) if isinstance(error, Blocked) else 'error_' + type(error).__name__
    if isinstance(error, BlockingIOError):
        reason = 'deployment_lock_busy'
    return dict(status='BLOCKED', phase=phase, reason=reason, **FLAGS)


def reference(revision):
    return 'dsig-rec-suite:' + revision


def rename_new(source, target, *, source_fd, target_fd):
    """Atomic rename that can never replace an existing file or directory (RENAME_NOREPLACE)."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renameat2(source_fd, os.fsencode(source), target_fd, os.fsencode(target), 1) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def write_private(fd, name, raw):
    child = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    with os.fdopen(child, 'wb') as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


@contextlib.contextmanager
def directory(path, owner):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        checked_dir(fd, owner)
        yield fd
    finally:
        os.close(fd)


@contextlib.contextmanager
def evidence_dir(paths, revision, owner, *, create=False):
    need(isinstance(revision, str) and re.fullmatch(SHA, revision), 'invalid_revision')
    with directory(paths.evidence, owner) as parent:
        if create:
            try:
                os.mkdir(revision, 0o700, dir_fd=parent)
                os.fsync(parent)
            except FileExistsError:
                pass
        try:
            fd = os.open(revision, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        except FileNotFoundError:
            raise Blocked('previous_phase_missing') from None
        try:
            checked_dir(fd, owner)
            yield fd
        finally:
            os.close(fd)


def exists(fd, name):
    try:
        os.stat(name, dir_fd=fd, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def publish(fd, name, raw):
    temporary = '.admission-' + secrets.token_hex(16)
    try:
        write_private(fd, temporary, raw)
        rename_new(temporary, name, source_fd=fd, target_fd=fd)
    except FileExistsError:
        raise Blocked('already_exists') from None
    finally:
        if exists(fd, temporary):
            os.unlink(temporary, dir_fd=fd)
    os.fsync(fd)


def publish_raw(fd, phase, value):
    """Raw results, content-addressed: a crash before the evidence file cannot block a new run."""
    raw = canonical(value)
    name = 'raw-%s-%s.json' % (phase, sha(raw))
    if not exists(fd, name):
        publish(fd, name, raw)
    need(read_private(fd, name, os.fstat(fd).st_uid) == raw, 'raw_results_conflict')
    return sha(raw)


def read_phase(fd, name, owner):
    need(exists(fd, name), 'previous_phase_missing')
    return read_private(fd, name, owner)


def inspect_image(value, invoke):
    rows = json.loads(invoke([DOCKER, 'image', 'inspect', value]))
    need(type(rows) is list and len(rows) == 1, 'image_inspection')
    return rows[0]


def image_ok(obj, revision, image):
    cfg = obj['Config']
    labels = cfg.get('Labels') or {}
    return (obj['Id'] == image and labels.get('org.opencontainers.image.revision') == revision
            and labels.get('com.dsig.image.role') != 'test-only' and not cfg.get('Volumes')
            and cfg['User'] == '10001:10001' and obj['Os'] == 'linux' and obj['Architecture'] == 'amd64')


def tag_owner(ref, invoke):
    """The image ID behind a tag, None when the tag does not exist. Any other error propagates."""
    listed = invoke([DOCKER, 'image', 'ls', '--no-trunc', '--format', '{{.Repository}}:{{.Tag}}']).decode().split()
    return inspect_image(ref, invoke)['Id'] if ref in listed else None


def store_semantics(invoke):
    """What an image ID means on this engine: the config digest (classic) or the OCI descriptor digest."""
    status = json.loads(invoke([DOCKER, 'info', '--format', '{{json .DriverStatus}}']))
    return ('descriptor' if any(row == ['driver-type', 'io.containerd.snapshotter.v1'] for row in status or [])
            else 'config')


def archive_semantics(image, policy):
    return 'config' if image == policy['config_digest'] else 'descriptor'


def docker_load(stream):
    os.lseek(stream.fileno(), 0, os.SEEK_SET)
    subprocess.run([DOCKER, 'image', 'load'], stdin=stream, check=True, capture_output=True, timeout=600,
                   env={'PATH': '/usr/bin:/bin', 'HOME': '/root', 'DOCKER_HOST': 'unix:///var/run/docker.sock'})


def copy_private(source_fd, name, target_fd, owner):
    child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=source_fd)
    with os.fdopen(child, 'rb') as source:
        info = os.fstat(source.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid == owner and stat.S_IMODE(info.st_mode) == 0o600
             and info.st_nlink == 1 and 0 < info.st_size <= LIMIT, 'unsafe_artifact')
        out = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=target_fd)
        with os.fdopen(out, 'wb') as target:
            count = 0
            for chunk in iter(lambda: source.read(1024 * 1024), b''):
                count += len(chunk)
                need(count <= info.st_size, 'unsafe_artifact')
                target.write(chunk)


def stream_sha(stream):
    # pread: never a stale Python buffer, never moves the shared offset.
    h, offset = hashlib.sha256(), 0
    for chunk in iter(lambda: os.pread(stream.fileno(), 1024 * 1024, offset), b''):
        h.update(chunk)
        offset += len(chunk)
    return h.hexdigest()


def load(revision, artifact, ci, *, paths=Paths(), owner=0, invoke=command, loader=docker_load):
    """ci: a fresh rec_ci_evidence_orchestration.review result for this commit."""
    try:
        with evidence_dir(paths, revision, owner, create=True) as out, \
                directory(paths.staging, owner), \
                tempfile.TemporaryDirectory(prefix='.load-', dir=paths.staging) as private, \
                directory(private, owner) as copy:
            with directory(artifact, owner) as source:
                need(set(os.listdir(source)) == {'manifest.json', 'image.tar.gz'}, 'unexpected_artifact_files')
                for name in ('manifest.json', 'image.tar.gz'):
                    copy_private(source, name, copy, owner)
            # From here on only this descriptor is read: swapping the artifact has no effect.
            with open(os.open('image.tar.gz', os.O_RDONLY | os.O_NOFOLLOW, dir_fd=copy), 'rb') as stream:
                held = os.fstat(stream.fileno())
                review = preload(private, ci, owner=owner)
                need(review['status'] == 'PASS' and review['git_commit'] == revision, 'artifact_rejected')
                manifest = decode(read_private(copy, 'manifest.json', owner))
                need(digest(manifest) == review['manifest_sha256'], 'artifact_rejected')
                image = review['image_id']
                policy = inspect_tar(stream, image_id=image, commit=revision,
                                     uncompressed_size=manifest['uncompressed_size'])
                need(policy['status'] == 'PASS' and policy.get('layer_content_verified') is True
                     and set(policy['checks']) == TAR_CHECKS and all(v is True for v in policy['checks'].values()),
                     'tar_policy_rejected')
                need(archive_semantics(image, policy) == store_semantics(invoke), 'image_store_semantics_mismatch')
                ref = reference(revision)
                need(tag_owner(ref, invoke) in (None, image), 'tag_already_exists')
                before = images.observe(invoke=invoke)
                need(before['status'] == 'PASS', 'image_inventory')
                if image not in before['images']:
                    need(stream_sha(stream) == review['archive_sha256'], 'archive_changed')
                    loader(stream)
                    # ctime is ignored: only the bytes and the inode matter here.
                    need(stream_sha(stream) == review['archive_sha256']
                         and identity(held)[:3] == identity(os.fstat(stream.fileno()))[:3], 'archive_changed')
                    after = images.observe(invoke=invoke)
                    need(after['status'] == 'PASS' and images.compare(
                        before['images'], after['images'], candidate=image)['status'] == 'PASS',
                        'unexpected_images_after_load')
            obj = inspect_image(image, invoke)
            need(image_ok(obj, revision, image), 'loaded_image_rejected')
            current = tag_owner(ref, invoke)
            need(current in (None, image), 'tag_already_exists')
            if current is None:
                invoke([DOCKER, 'image', 'tag', image, ref])
            need(tag_owner(ref, invoke) == image and image_ok(inspect_image(ref, invoke), revision, image),
                 'tag_rejected')
            record = dict(schema_version=1, scope='rec_candidate_image_load', git_commit=revision, image_id=image,
                          image_reference=ref, run_id=ci['run_id'], run_attempt=ci['run_attempt'],
                          archive_sha256=review['archive_sha256'], manifest_sha256=review['manifest_sha256'],
                          report_sha256=ci['report_sha256'], config_digest=policy['config_digest'],
                          manifest_digest=policy['manifest_digest'], **FLAGS)
            raw = canonical(record)
            # Same load repeated after a crash: identical record, nothing rewritten.
            if not (exists(out, LOAD) and read_private(out, LOAD, owner) == raw):
                publish(out, LOAD, raw)
            return dict(record, status='PASS', phase='load')
    except ERRORS as error:
        return blocked('load', error)


def load_record(fd, revision, owner):
    record = decode(read_phase(fd, LOAD, owner))
    need(record['scope'] == 'rec_candidate_image_load' and record['git_commit'] == revision
         and re.fullmatch(IMAGE, record['image_id']) and record['image_reference'] == reference(revision)
         and type(record['run_id']) is int and record['run_id'] > 0
         and all(record[k] is False for k in FLAGS), 'load_record')
    return record


def prove_ci(revision, retrieve, *, paths=Paths(), owner=0):
    """retrieve(commit=, run_id=, attempt=) -> rec_ci_readonly_client result, authenticated."""
    try:
        with evidence_dir(paths, revision, owner) as out:
            need(not exists(out, 'ci-proof.json'), 'already_exists')
            record = load_record(out, revision, owner)
            facts = retrieve(commit=revision, run_id=record['run_id'], attempt=record['run_attempt'])
            jobs = facts.get('jobs')
            need(facts['status'] == 'PASS' and facts['metadata_authenticated'] is True
                 and all(v is True for v in facts['checks'].values())
                 and (facts['git_commit'], facts['run_id'], facts['run_attempt'])
                 == (revision, record['run_id'], record['run_attempt'])
                 and type(jobs) is list and len(jobs) == len({j['id'] for j in jobs}) == 5
                 and all(j['conclusion'] == 'success' for j in jobs), 'ci_not_proven')
            proof = dict(CLOSED, git_commit=revision, exact_commit_ci_verified=True, run_id=facts['run_id'],
                         run_attempt=facts['run_attempt'], branch='main', event='push', workflow='ci.yml',
                         jobs_verified=len(jobs), jobs=jobs, facts_sha256=publish_raw(out, 'ci', facts))
            publish(out, 'ci-proof.json', canonical(proof))
            return dict(proof, status='PASS', phase='prove-ci', activation_executed=False)
    except ERRORS as error:
        return blocked('prove-ci', error)


def image_report_ok(report, revision, image):
    return (report['status'] == 'PASS' and report['git_commit'] == revision and report['image_id'] == image
            and report['qualification_local'] is True and report['ci_local'] is False
            and report['revision_required'] is True and report['production_authorized'] is False
            and report['checks'] == IMAGE_CHECKS)


def checkout_ok(checkout, revision, owner):
    """The sources compared with the image: exact commit, clean, owned by the caller."""
    path = Path(checkout)
    need(path.is_absolute() and path.resolve() == path and path.lstat().st_uid == owner, 'unsafe_checkout')

    def git(*args):
        return subprocess.run(['git', '-C', str(path), *args], check=True, capture_output=True,
                              timeout=60).stdout.decode().strip()
    need(git('rev-parse', 'HEAD') == revision and not git('status', '--porcelain', '--untracked-files=no'),
         'checkout_mismatch')


def verify_image(revision, checkout, verifier, *, paths=Paths(), owner=0):
    """verifier(checkout, commit, image): scripts/verify-prod-image.py, qualification_local + require_revision."""
    try:
        with evidence_dir(paths, revision, owner) as out:
            need(not exists(out, 'image-verification.json'), 'already_exists')
            record = load_record(out, revision, owner)
            checkout_ok(checkout, revision, owner)
            report = verifier(checkout, revision, record['image_id'])
            need(image_report_ok(report, revision, record['image_id']), 'image_content_rejected')
            publish(out, 'image-verification.json', canonical(report))
            return dict(report, phase='verify-image', **{k: v for k, v in FLAGS.items() if k not in report})
    except ERRORS as error:
        return blocked('verify-image', error)


# Runs in the candidate image: the real handlers write a full synthetic business case into a
# fresh database, handed back encrypted under a throw-away key so that the active image can open it.
BUSINESS_WORKER = r"""
import base64, json, os, pathlib, secrets, subprocess, sys, tempfile, urllib.request
from contextlib import closing
import operations
from rec_synthetic_business_probe import exercise

key = sys.stdin.buffer.readline(256).strip().decode("ascii")
work = pathlib.Path(tempfile.mkdtemp(prefix="dsig-pra-"))
db = work / "synthetic.sqlite3"
token = secrets.token_urlsafe(48)
env = dict(PATH="/usr/local/bin:/usr/bin:/bin", DSIG_ENV="REC", DSIG_DB=str(db), DSIG_CONTAINER="0",
           HOME=str(work), PYTHONDONTWRITEBYTECODE="1", DSIG_ADMIN_TOKEN=token)
app = subprocess.Popen([sys.executable, "-B", "-c",
    "import server\nwith server.connect(): pass\nh = server.BoundedHTTPServer(('127.0.0.1', 0), server.Handler)\n"
    "print(h.server_address[1], flush=True)\nh.serve_forever()"], env=env, stdout=subprocess.PIPE,
    stderr=subprocess.DEVNULL)
try:
    port = int(app.stdout.readline(64))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base = "http://127.0.0.1:" + str(port)
    for path, status in (("/api/health", "ok"), ("/api/ready", "ready")):
        with opener.open(base + path, timeout=5) as response:
            if json.load(response)["status"] != status:
                raise ValueError("health rejected")
    facts = exercise(opener, base, token, lambda: closing(operations.readonly(db)))
finally:
    app.kill()
    app.wait()
operations.verify(db)
with closing(operations.readonly(db)) as conn:
    if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("foreign keys")
    written = {t: conn.execute("SELECT count(*) FROM " + t).fetchone()[0]
               for t in ("requests", "opportunities", "quotes", "missions", "invoices", "payments")}
os.environ["DSIG_BACKUP_KEY"] = key
archive = work / "written.dsigbak"
operations.encrypted_backup(db, archive, pathlib.Path.cwd() / "dist")
print(json.dumps({"facts": facts, "written": written}))
print(base64.b64encode(archive.read_bytes()).decode("ascii"))
"""
# Not exec: as PID 1 the tests that bind a socket peer to its process are rightly refused.
SUITE = ('mkdir /tmp/suite && tar -xf - -C /tmp/suite && cd /tmp/suite && '
         '{ env DSIG_ENV=REC PYTHONDONTWRITEBYTECODE=1 python -m unittest || exit 1; }')
DERIVATIVE = """ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
RUN apt-get update && apt-get install -y --no-install-recommends git util-linux && rm -rf /var/lib/apt/lists/*
USER 10001:10001
"""


def unit_suite(image, ref, revision, checkout, *, invoke=command, timeout=3600, derivative=DERIVATIVE):
    """The whole suite, in a test-only derivative of the LOADED image: no rebuild, network, mount or port."""
    env = {'PATH': '/usr/bin:/bin', 'HOME': '/root', 'DOCKER_HOST': 'unix:///var/run/docker.sock'}
    name = 'dsig-admission-suite-' + secrets.token_hex(16)
    tag = 'dsig-rec-admission-suite:' + secrets.token_hex(16)
    # BuildKit needs a named base: pin the name to the image before and after the build.
    need(inspect_image(ref, invoke)['Id'] == image, 'tag_moved')
    try:
        # --iidfile is not uniform across builders: a never-reused tag identifies our build instead.
        subprocess.run([DOCKER, 'build', '--pull=false', '--build-arg', 'BASE_IMAGE=' + ref, '--label',
                        'com.dsig.image.role=test-only', '-t', tag, '-'], input=derivative.encode(), check=True,
                       capture_output=True, timeout=900, env=env)
        need(inspect_image(ref, invoke)['Id'] == image, 'tag_moved')
        obj = inspect_image(tag, invoke)
        built = obj['Id']
        base = inspect_image(image, invoke)['RootFS']['Layers']
        need(obj['Config']['Labels']['com.dsig.image.role'] == 'test-only'
             and obj['Config']['Labels']['org.opencontainers.image.revision'] == revision
             and obj['RootFS']['Layers'][:len(base)] == base, 'derivative_rejected')
        with tempfile.TemporaryFile() as source:
            subprocess.run(['git', '-C', str(checkout), '-c', 'core.autocrlf=false', 'archive', revision],
                           stdout=source, check=True, timeout=120)
            source.seek(0)
            try:
                run = subprocess.run([DOCKER, 'run', '--rm', '-i', '--pull=never', '--name', name, '--network=none',
                                      '--read-only', '--tmpfs', '/tmp:rw,exec,nosuid,nodev,size=512m,mode=1777',
                                      '--cap-drop=ALL', '--security-opt=no-new-privileges', '--log-driver=none',
                                      '--no-healthcheck', '--entrypoint', '/bin/sh', '-w', '/tmp', built, '-ec', SUITE],
                                     stdin=source, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     timeout=timeout, env=env)
            finally:
                subprocess.run([DOCKER, 'container', 'rm', '--force', name], capture_output=True, timeout=60,
                               env=env, check=False)
        text = run.stdout.decode('utf-8', 'replace')
        count = re.findall(r'^Ran ([0-9]+) tests? in ', text, re.M)
        verdict = re.findall(r'^(OK|FAILED|NO TESTS RAN)(?: \((.*)\))?$', text, re.M)
        tests = int(count[0]) if len(count) == 1 else 0
        return dict(passed=run.returncode == 0 and tests > 0 and [v[0] for v in verdict] == ['OK'],
                    tests=tests, exit_code=run.returncode, summary=verdict[-1][1] if verdict else None,
                    failures=sorted(set(re.findall(r'^(?:FAIL|ERROR): ([\w. ()]{1,200})', text, re.M)))[:20],
                    output_sha256=sha(run.stdout))
    finally:
        subprocess.run([DOCKER, 'image', 'rm', tag], capture_output=True, timeout=60, env=env, check=False)


def consolidated(revision, image, baseline, baseline_image):
    """The existing isolated consolidated workload, driven by a throw-away journal."""
    def manifest(release, identifier):
        return dict(release_id=release, image_id=identifier, environment='REC', production_authorized=False,
                    startup_authorized=False)
    with tempfile.TemporaryDirectory(prefix='dsig-admission-journal-') as path, \
            Journal(path, owner=os.getuid()) as journal:
        record = journal.prepare(baseline, revision, digest('admission'))
        for state in ('BACKUP_VERIFIED', 'AUTHORIZED'):
            record = journal.advance(record['transaction_id'], record['head'], state, digest('admission'))
        return execute(record, manifest(baseline, baseline_image), manifest(revision, image),
                       expected_head=record['head'], consolidated=True)


@dataclass(frozen=True)
class Runners:
    suite: object = unit_suite
    consolidated: object = consolidated
    restore: object = pra_restore.run_image      # (image, key, payload) -> (report, migrated)
    business: object = None                      # (image, key) -> (report, database)
    containers: object = inventory

    def write(self, image, key):
        return (self.business or (lambda i, k: pra_restore.run_image(i, k, b'', worker=BUSINESS_WORKER)))(image, key)


def restored(report):
    return (all(report.get(k) == 'PASS' for k in REPORT_KEYS) and report.get('rows_preserved') is True
            and report.get('sessions_invalidated') is True and type(report.get('rows')) is int and report['rows'] > 0)


def qualify(revision, checkout, backup, key, *, paths=Paths(), owner=0, invoke=command, runners=Runners()):
    """key: the REC backup key. backup: an encrypted archive of the active release's database."""
    from cryptography.fernet import Fernet
    try:
        with rec_registry_cli.exclusive_lock(paths.lock, owner), Registry(paths.registry, owner=owner) as store, \
                evidence_dir(paths, revision, owner) as out:
            need(not exists(out, NAMES[0]), 'already_exists')
            record = load_record(out, revision, owner)
            image, ref = record['image_id'], record['image_reference']
            report = decode(read_phase(out, NAMES[2], owner))
            need(image_report_ok(report, revision, image), 'image_content_rejected')
            checkout_ok(checkout, revision, owner)
            need(image_ok(inspect_image(image, invoke), revision, image)
                 and inspect_image(ref, invoke)['Id'] == image, 'candidate_image_rejected')
            pointer, snapshot = store.active()
            active, _ = store.release(pointer['active_release'])
            baseline = active['image_id']
            need(active['release_id'] != revision and baseline != image
                 and local_image(active, invoke=invoke)['status'] == 'PASS', 'baseline_rejected')
            payload, stamp = read_archive(backup, owner)
            operations.decrypt(payload, Fernet(key.encode()))
            containers = set(runners.containers(invoke))
            raw = dict(scope='rec_candidate_qualification', git_commit=revision, image_id=image,
                       baseline_release=active['release_id'], baseline_image_id=baseline, backup_sha256=sha(payload))
            checks = dict(image_integrity=True)
            # Forward: the candidate opens the real backup. Backward: the active image opens the result.
            forward, migrated = runners.restore(image, key, payload)
            backward, _ = runners.restore(baseline, key, migrated)
            control, _ = runners.restore(baseline, key, payload)
            raw.update(forward=forward, backward=backward, control=control)
            checks['forward_restore'] = restored(forward)
            checks['backward_restore'] = restored(backward) and backward['rows'] >= forward['rows']
            checks['sqlite_compatibility'] = (restored(control) and control['rows'] == forward['rows']
                and all(r['sqlite_integrity'] == r['foreign_keys'] == 'PASS' and r['rows_preserved'] is True
                        for r in (forward, backward, control)))
            checks['application_startup'] = all(r['health'] == r['ready'] == 'PASS'
                                                for r in (forward, backward, control))
            need(all(checks.values()), 'restore_rejected')
            lifecycle = runners.consolidated(revision, image, active['release_id'], baseline)
            throwaway = Fernet.generate_key().decode()
            written, database = runners.write(image, throwaway)
            raw.update(consolidated=lifecycle, business=written)
            expected = BUSINESS_KEYS - {'health', 'ready', 'schema', 'sqlite_integrity', 'synthetic_data_only'}
            checks['business_api_write'] = (lifecycle['status'] == 'PASS'
                and lifecycle['cleanup_independently_verified'] is True
                and exact_result(written['facts'], dict.fromkeys(expected, True))
                and len(written['written']) == 6 and all(n > 0 for n in written['written'].values()))
            need(checks['business_api_write'], 'business_write_rejected')
            rollback, _ = runners.restore(baseline, throwaway, database)
            raw['business_rollback'] = rollback
            checks['business_rollback'] = restored(rollback) and rollback['rows'] >= sum(written['written'].values())
            need(checks['business_rollback'], 'business_rollback_rejected')
            suite = runners.suite(image, ref, revision, checkout, invoke=invoke)
            raw['unit_suite'] = suite
            checks['local_regression'] = suite['passed'] is True and suite['tests'] > 0
            if not checks['local_regression']:
                return dict(blocked('qualify', Blocked('unit_suite_failed')), unit_suite=suite)
            need(len(checks) == 8 and all(v is True for v in checks.values()), 'incomplete')
            need(set(runners.containers(invoke)) == containers, 'container_inventory_changed')
            need(read_archive(backup, owner) == (payload, stamp) and store.active() == (pointer, snapshot)
                 and store.release(active['release_id'])[0] == active
                 and inspect_image(ref, invoke)['Id'] == image
                 and decode(read_private(out, NAMES[2], owner)) == report, 'inputs_changed')
            result = dict(CLOSED, git_commit=revision, image_id=image, baseline_image_id=baseline,
                          qualification_status='LOCAL_PASS', checks=checks,
                          raw_results_sha256=publish_raw(out, 'qualification', raw))
            publish(out, NAMES[0], canonical(result))
            return dict(result, status='PASS', phase='qualify', activation_executed=False, unit_tests=suite['tests'])
    except ERRORS as error:
        return blocked('qualify', error)


def derive_qualification(local, ci, report, proofs):
    checks = local['checks']
    q = dict(type='isolated_candidate', status='QUALIFIED_INACTIVE', new_release_activation_authorized=False,
             ci_run_id=ci['run_id'],
             evidence=dict(qualification_sha256=sha(proofs[0]), ci_proof_sha256=sha(proofs[1])),
             local_regression_verified=checks['local_regression'],
             image_content_verified=checks['image_integrity'] and report['checks']['content_matches'] == 'PASS',
             exact_commit_ci_verified=ci['exact_commit_ci_verified'],
             forward_restore_verified=checks['forward_restore'],
             backward_restore_verified=checks['backward_restore'],
             application_startup_verified=checks['application_startup'],
             business_api_write_verified=checks['business_api_write'],
             business_rollback_verified=checks['business_rollback'],
             revision_label_verified=report['checks']['revision'] == 'PASS')
    need(all(q[k] is True for k in REQUIRED), 'qualification_incomplete')
    return q


def candidate_config(raw, old, new):
    """The approved bytes of the active release, with only services.dsig.image replaced."""
    before, after = json.dumps(old).encode(), json.dumps(new).encode()
    need(raw.count(before) == 1, 'ambiguous_image_reference')
    result = raw.replace(before, after)
    expected = decode(raw)
    need(expected['services']['dsig']['image'] == old, 'ambiguous_image_reference')
    expected['services']['dsig']['image'] = new
    need(decode(result) == expected, 'ambiguous_image_reference')
    return result


def register(revision, *, paths=Paths(), owner=0, invoke=command, after_publish=lambda: None):
    try:
        with rec_registry_cli.exclusive_lock(paths.lock, owner), Registry(paths.registry, owner=owner) as store, \
                evidence_dir(paths, revision, owner) as out:
            record = load_record(out, revision, owner)
            for name in NAMES:
                need(exists(out, name), 'previous_phase_missing')
            proofs = rec_registry_cli.evidence(paths.evidence, revision, owner)
            local, ci = decode(proofs[0]), decode(proofs[1])
            need(local['image_id'] == record['image_id'] and ci['run_id'] == record['run_id'], 'evidence_mismatch')
            read_phase(out, 'raw-qualification-%s.json' % local['raw_results_sha256'], owner)
            for prefix, value in (('qualification', local['raw_results_sha256']), ('ci', ci['facts_sha256'])):
                need(sha(read_phase(out, 'raw-%s-%s.json' % (prefix, value), owner)) == value, 'raw_results_conflict')
            pointer, snapshot = store.active()
            before = {e['release_id'] for e in store.inventory()}
            active, config = store.release(pointer['active_release'])
            ref = reference(revision)
            candidate = candidate_config(config, active['image_reference'], ref)
            manifest = dict(schema_version=1, release_id=revision, release_name='dsig-rec-' + revision[:12],
                            environment='REC', git_commit=revision, image_id=record['image_id'], image_reference=ref,
                            configuration_file='compose.approved.json', configuration_sha256=sha(candidate),
                            qualification=derive_qualification(local, ci, proofs[2], proofs),
                            production_authorized=False, startup_authorized=False)
            need(local_image(manifest, invoke=invoke)['status'] == 'PASS', 'local_image_rejected')
            already = revision in before
            if already:
                # Crash after the rename: verify what is there, never rewrite it.
                need(store.release(revision) == (manifest, candidate), 'already_registered_differently')
                os.fsync(store.fd)
            else:
                need(plan(active, config, manifest, candidate, *proofs)['status'] == 'PASS', 'plan_rejected')
                need(inactive_plan(store, manifest, candidate)['status'] == 'PASS', 'inactive_plan_rejected')
                raw = canonical(manifest)
                with directory(paths.staging, owner) as staging:
                    name = '.register-' + secrets.token_hex(16)
                    os.mkdir(name, 0o700, dir_fd=staging)
                    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=staging)
                    files = {'compose.approved.json': candidate, 'manifest.json': raw, 'SHA256SUMS':
                             (sha(candidate) + '  compose.approved.json\n' + sha(raw) + '  manifest.json\n').encode()}
                    try:
                        checked_dir(fd, owner)
                        for filename, data in files.items():
                            write_private(fd, filename, data)
                        os.fsync(fd)
                        need(store.active() == (pointer, snapshot)
                             and rec_registry_cli.evidence(paths.evidence, revision, owner) == proofs, 'inputs_changed')
                        rename_new(name, revision, source_fd=staging, target_fd=store.fd)
                        os.fsync(store.fd)
                        os.fsync(staging)
                    except BaseException:
                        if exists(staging, name):
                            for filename in os.listdir(fd):
                                os.unlink(filename, dir_fd=fd)
                            os.rmdir(name, dir_fd=staging)
                        raise
                    finally:
                        os.close(fd)
                after_publish()
            entries = store.inventory()
            need({e['release_id'] for e in entries} == before | {revision}
                 and [e['release_id'] for e in entries if e['active']] == [pointer['active_release']]
                 and store.active() == (pointer, snapshot), 'active_pointer_changed')
            need(store.simulate(revision, *proofs)['status'] == 'PASS', 'simulation_rejected')
            return dict(status='PASS', phase='register', release_id=revision, image_id=record['image_id'],
                        manifest_sha256=sha(canonical(manifest)), configuration_sha256=sha(candidate),
                        active_release=pointer['active_release'], active_pointer_sha256=sha(snapshot),
                        already_registered=already, qualification='QUALIFIED_INACTIVE', **FLAGS)
    except ERRORS as error:
        return blocked('register', error)
