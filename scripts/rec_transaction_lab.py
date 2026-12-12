"""Exercise the real REC orchestrator against a private disposable Docker daemon.

Runs only inside scripts/rec-transaction-lab. Containers, Compose, signatures,
ledgers, journals, crashes and data are real. The business attestation, restore
and release-gate documents are synthetic inputs: their producers are qualified
elsewhere; here only their enforcement is measured.
"""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import rec_approval_replay
import rec_authority_provision as provision
import rec_key_generation as key_generations
import rec_key_rotation as rotation
import rec_operational_executor as executor
import rec_operational_ledger
import rec_operational_orchestrator as orch
from prod_authorization import canonical as sign_bytes
from rec_business_evidence import CHECKS
from rec_key_rotation_approval import ACTIVATE as KEY_ACTIVATE, ROLLBACK as KEY_ROLLBACK
from rec_operational_approval import PURPOSE as OPERATIONAL
from rec_promotion_plan import REQUIRED
from rec_registry_cli import exclusive_lock
from rec_registry_reader import sha
from rec_rollback_approval import PURPOSE as ROLLBACK
from rec_signed_approval import PURPOSE as REHEARSAL
from scripts.rec_b2 import ARCHIVE
from rec_restore_qualification import CHECKS as RESTORE_CHECKS, SCOPE as RESTORE_SCOPE
from rec_transaction_journal import digest

SOURCE, TARGET = 'a' * 40, 'b' * 40
BASE = 'dsig-lab:base'
P = orch.Paths()
K = rotation.Paths()
STATE = P.journal.parent
NOW = '%Y-%m-%dT%H:%M:%SZ'
BACKUP_KEY = Fernet.generate_key().decode()
NEW_KEY = Fernet.generate_key().decode()
INSERT = ("import sqlite3;d=sqlite3.connect('/app/data/requests.sqlite3');"
          "d.execute(\"INSERT OR IGNORE INTO requests(id,nom,org,email,besoin,solution,message) "
          "VALUES('lab','n','o','e@example.invalid','b','s','m')\");d.commit()")
DELETE = ("import sqlite3;d=sqlite3.connect('/app/data/requests.sqlite3');"
          "d.execute(\"DELETE FROM requests WHERE id='lab'\");d.commit()")
COUNT = ("import sqlite3;print(sqlite3.connect('file:%s/requests.sqlite3?mode=ro',uri=True)"
         ".execute(\"select count(*) from requests where id='lab'\").fetchone()[0])")


def docker(*args, check=True):
    done = subprocess.run(['/usr/bin/docker', *args], capture_output=True, text=True)
    if check and done.returncode:
        raise RuntimeError('docker ' + args[0] + ': ' + done.stderr[-300:])
    return done.stdout.strip()


def private(path):
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o700)


def write(path, raw):
    path.write_bytes(raw)
    path.chmod(0o600)


def raw(value):
    return json.dumps(value, sort_keys=True).encode()


def rec_ids():
    return docker('ps', '-aq', '--no-trunc', '--filter', 'label=com.docker.compose.project=dsig-rec').split()


class Keys:
    def __init__(self):
        self.k = {r: Ed25519PrivateKey.generate() for r in ('rehearsal', 'operational', 'business')}

    def public(self, role):
        return self.k[role].public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)

    def authorities(self, head):
        values = dict(revocation_head=head)
        for role in self.k:
            values[role + '_public'] = self.public(role)
            values[role + '_pin'] = hashlib.sha256(self.public(role)).hexdigest()
        return orch.Authorities(**values)

    def sign(self, role, payload, *, age=1, validity=300):
        issued = datetime.now(timezone.utc) - timedelta(seconds=age)
        p = dict(payload, issued_at=issued.strftime(NOW),
                 expires_at=(issued + timedelta(seconds=validity)).strftime(NOW))
        return dict(payload=p, signature=base64.b64encode(self.k[role].sign(sign_bytes(p))).decode())

    def bound(self, role, purpose, bindings, **kw):
        return self.sign(role, dict(bindings, schema=1, purpose=purpose, environment='REC'), **kw)

    def business(self, r, **changes):
        report = dict(environment='REC', transaction_id=r['transaction_id'], release_id=r['release_id'],
                      journal_head=r['journal_head'], generation_sha256=r['generation_sha256'],
                      checks=dict(dict.fromkeys(CHECKS, True), **changes), production_authorized=False)
        return self.sign('business', dict(purpose='DSIG-REC-BUSINESS-EVIDENCE-V1', report=report))


def image(revision, *changes):
    cid = docker('create', BASE)
    args = []
    for change in ('LABEL org.opencontainers.image.revision=' + revision,
                   'HEALTHCHECK --interval=1s --timeout=5s --retries=3 CMD ["python","-c",'
                   '"import urllib.request; urllib.request.urlopen(\'http://127.0.0.1:8080/api/ready\', timeout=3).read()"]',
                   *changes):
        args += ['--change', change]
    ref = 'dsig-rec-suite:' + revision
    docker('commit', *args, cid, ref)
    docker('rm', '-f', cid)
    return docker('image', 'inspect', '--format', '{{.Id}}', ref)


def config(revision, key):
    service = dict(
        image='dsig-rec-suite:' + revision, read_only=True, cap_drop=['ALL'],
        security_opt=['no-new-privileges:true'], tmpfs=['/tmp'], mem_limit='536870912', cpus=2, pids_limit=128,
        environment=dict(DSIG_ENV='REC', DSIG_HTTPS_ORIGIN='https://rec.dsig-consulting.com',
                         DSIG_CLAMD_SOCKET='/run/dsig-clamav/clamd.ctl', DSIG_BACKUP_KEY=key,
                         DSIG_ADMIN_TOKEN='synthetic-lab-token-not-a-secret-0001'),
        ports=[dict(mode='ingress', host_ip='127.0.0.1', target=8080, published='8300', protocol='tcp')],
        networks=dict(default={}, edge=dict(aliases=['dsig-rec'])),
        volumes=[dict(type='volume', source='data', target='/app/data'),
                 dict(type='bind', source='/run/clamav', target='/run/dsig-clamav', read_only=True)])
    return dict(name='dsig-rec', services=dict(dsig=service),
                volumes=dict(data=dict(name='dsig-rec_dsig-data')),
                networks=dict(default=dict(name='dsig-rec_default'), edge=dict(name='edge', external=True)))


def protected():
    """Everything the transaction must leave alone, measured outside the code under test."""
    out = {}
    for cid in docker('ps', '-aq', '--no-trunc').split():
        o = json.loads(docker('inspect', cid))[0]
        if (o['Config']['Labels'] or {}).get('com.docker.compose.project') != 'dsig-rec':
            out[cid] = [o['Name'], o['Image'], o['State']['StartedAt'], o['State']['Status'], o['RestartCount']]
    out['volumes'] = docker('volume', 'ls', '-q').split()
    out['rec_volume'] = docker('volume', 'inspect', '--format', '{{.CreatedAt}}', 'dsig-rec_dsig-data')
    return out


class World:
    """One fresh REC deployment; the data volume and the protected neighbours are kept."""

    def __init__(self, *, target=(), key=BACKUP_KEY):
        self.keys = Keys()
        for cid in rec_ids():
            docker('rm', '-f', cid)
        for path in (P.registry, P.evidence, P.qualification, P.rehearsal_ledger.parent, P.operational_ledger.parent,
                     P.revocations, K.generations, K.retired, STATE):
            shutil.rmtree(path, ignore_errors=True)
        for path in (P.compose, P.registry, P.evidence, P.qualification, STATE, P.journal, P.operational,
                     P.archive, P.backups, P.rehearsal_ledger.parent, P.operational_ledger.parent, P.revocations,
                     P.lock.parent, K.generations, K.retired):
            private(path)
        write(P.lock, b'')
        rec_approval_replay.initialize(P.rehearsal_ledger)
        rec_operational_ledger.initialize(P.operational_ledger)
        self.head = provision.init_revocations(P.revocations)['revocation_head']
        self.images = {SOURCE: image(SOURCE), TARGET: image(TARGET, *target)}
        self.config = {r: raw(config(r, key)) for r in self.images}
        self.release(SOURCE, {})
        self.evidence()
        # Same indented layout as the pointer installed on REC: rollback must restore these exact bytes.
        self.pointer = (json.dumps(dict(schema_version=1, active_release=SOURCE, previous_release=None,
                                        environment='REC', production_authorized=False),
                                   indent=2, sort_keys=True) + '\n').encode()
        write(P.registry / 'active.json', self.pointer)
        write(P.compose / orch.COMPOSE, self.config[SOURCE])
        done = subprocess.run(list(executor.COMMAND), capture_output=True, text=True, timeout=120)
        if done.returncode:
            raise RuntimeError(done.stderr[-600:])
        manifest = json.loads((P.registry / SOURCE / 'manifest.json').read_bytes())
        for _ in range(60):
            try:
                orch.generation(manifest, orch.command)
                break
            except (ValueError, KeyError):
                time.sleep(1)
        self.cid, = rec_ids()
        docker('exec', self.cid, 'python', '-c', INSERT)
        self.protected = protected()
        self.a = self.keys.authorities(self.head)
        self.o = orch.Orchestrator(self.a)

    def release(self, revision, qualification):
        cfg = self.config[revision]
        m = raw(dict(schema_version=1, release_id=revision, release_name='lab', environment='REC',
                     git_commit=revision, image_id=self.images[revision],
                     image_reference='dsig-rec-suite:' + revision, configuration_file='compose.approved.json',
                     configuration_sha256=sha(cfg), qualification=qualification, production_authorized=False,
                     startup_authorized=False))
        d = P.registry / revision
        private(d)
        write(d / 'manifest.json', m)
        write(d / 'compose.approved.json', cfg)
        write(d / 'SHA256SUMS', (sha(cfg) + '  compose.approved.json\n' + sha(m) + '  manifest.json\n').encode())

    def evidence(self):
        flags = dict(activation_authorized=False, production_authorized=False, startup_authorized=False)
        local = raw(dict(flags, git_commit=TARGET, image_id=self.images[TARGET], baseline_image_id=self.images[SOURCE],
                         qualification_status='LOCAL_PASS', checks=dict.fromkeys(
                             ('local_regression', 'image_integrity', 'forward_restore', 'backward_restore',
                              'sqlite_compatibility', 'application_startup', 'business_api_write',
                              'business_rollback'), True)))
        ci = raw(dict(flags, git_commit=TARGET, exact_commit_ci_verified=True, run_id=12, branch='main', event='push',
                      workflow='ci.yml', jobs_verified=5, jobs=[dict(id=i, conclusion='success') for i in range(5)]))
        report = dict(status='PASS', git_commit=TARGET, image_id=self.images[TARGET], qualification_local=True,
                      ci_local=False, revision_required=True, production_authorized=False,
                      checks=dict.fromkeys(('source_manifest', 'immutable_reference', 'image_identity',
                                            'content_matches', 'revision'), 'PASS'))
        self.release(TARGET, dict(dict.fromkeys(REQUIRED, True), type='isolated_candidate', status='QUALIFIED_INACTIVE',
                                  new_release_activation_authorized=False, ci_run_id=12,
                                  evidence=dict(qualification_sha256=sha(local), ci_proof_sha256=sha(ci))))
        d = P.evidence / TARGET
        private(d)
        write(d / 'qualification-consolidated.json', local)
        write(d / 'ci-proof.json', ci)
        write(d / 'image-verification.json', raw(report))

    def ok(self, report):
        if report['status'] != 'PASS':
            raise AssertionError(report)
        return report

    def to_approved(self, *, restore='PASS'):
        self.ok(self.o.prepare(TARGET))
        archive = self.ok(self.o.backup())['archive_sha256']
        private(P.qualification / TARGET)
        exports = STATE / 'exports'
        private(exports)
        done = self.ok(self.o.export_backup(exports))
        if not ARCHIVE.fullmatch(done['archive']) or sha((exports / done['archive']).read_bytes()) != archive:
            raise AssertionError(done)
        if self.o.export_backup(exports)['status'] != 'BLOCKED':
            raise AssertionError('export overwritten')
        proof = dict(schema_version=1, scope=RESTORE_SCOPE, status=restore, archive_sha256=archive,
                     remote_archive_sha256=archive, checks=dict.fromkeys(RESTORE_CHECKS, True), differences=[],
                     releases=[SOURCE, TARGET], production_authorized=False)
        write(P.qualification / TARGET / 'restore-evidence.json', raw(dict(proof, evidence_sha256=digest(proof))))
        write(P.qualification / TARGET / 'release-gate.json', raw(dict(
            decision='GO', git_commit=TARGET, image_id=self.images[TARGET], production_authorized=False)))
        self.rehearsal = self.keys.bound('rehearsal', REHEARSAL, self.ok(self.o.rehearsal_bindings())['bindings'])
        self.ok(self.o.approve(self.rehearsal))

    def to_authorized(self):
        self.to_approved()
        bindings = self.ok(self.o.operational_bindings(self.rehearsal))['bindings']
        self.envelope = self.keys.bound('operational', OPERATIONAL, bindings)
        self.ok(self.o.authorize(self.rehearsal, self.envelope))

    def activate(self):
        return self.o.activate(self.rehearsal, self.envelope)

    def rollback_envelope(self):
        return self.keys.bound('operational', ROLLBACK, self.ok(self.o.rollback_bindings())['bindings'])

    def rolled_back(self):
        done = self.ok(self.o.rollback(self.rollback_envelope()))
        self.ok(self.o.close_rollback(self.keys.business(done)))
        if (P.registry / 'active.json').read_bytes() != self.pointer:
            raise AssertionError('pointer bytes not restored')

    def crash(self, name, replacement, call, *, owner=orch):
        """Really die at a chosen point, in a child process."""
        pid = os.fork()
        if pid == 0:
            try:
                with patch.object(owner, name, replacement):
                    call()
            finally:
                os._exit(1)
        code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        if code != 9:
            raise AssertionError('crash point not reached: %s' % code)

    def state(self):
        return self.o.status().get('journal_state')

    def facts(self):
        ids = rec_ids()
        img = docker('inspect', '--format', '{{.Image}}', ids[0]) if len(ids) == 1 else None
        pointer = json.loads((P.registry / 'active.json').read_bytes())['active_release']
        installed = (P.compose / orch.COMPOSE).read_bytes()
        return dict(state=self.state(), runtime={v: k for k, v in (('source', self.images[SOURCE]),
                                                                   ('target', self.images[TARGET]))}.get(img),
                    pointer={SOURCE: 'source', TARGET: 'target'}[pointer],
                    config='source' if installed == self.config[SOURCE] else
                           'target' if installed == self.config[TARGET] else 'unknown',
                    untouched=ids == [self.cid])

    def row(self):
        """Read the volume from outside, whatever the state of the REC container."""
        return docker('run', '--rm', '--network=none', '--user=10001:10001', '-v', 'dsig-rec_dsig-data:/v',
                      '--entrypoint', 'python', BASE, '-c', COUNT % '/v') == '1'


SCENARIOS = {}


def scenario(expected, **world):
    def register(fn):
        SCENARIOS[fn.__name__] = (fn, expected, world)
        return fn
    return register


def die(*_, **__):
    os._exit(9)


SRC = dict(runtime='source', pointer='source', config='source')
DONE = dict(state='COMMITTED', runtime='target', pointer='target', config='target')
NOTHING = dict(SRC, untouched=True)
BACK = dict(SRC, state='ROLLED_BACK', untouched=False)
DEAD = ('CMD ["python","-c","raise SystemExit(1)"]',)
UNREADY = ('CMD ["python","-c","import time; time.sleep(600)"]',)


@scenario(DONE)
def nominal(w):
    w.to_authorized()
    done = w.ok(w.activate())
    w.ok(w.o.commit(w.keys.business(done)))
    facts = w.facts()
    w.ok(w.o.archive())
    return facts


@scenario(dict(NOTHING, status='BLOCKED', mutated=False))
def wrong_image(w):
    """The approved tag is moved to another image after authorization."""
    w.to_authorized()
    docker('tag', w.images[SOURCE], 'dsig-rec-suite:' + TARGET)
    r = w.activate()
    return dict(w.facts(), status=r['status'], mutated=r['container_mutation_attempted'])


@scenario(dict(NOTHING, status='BLOCKED', state=None))
def invalid_signature(w):
    w.to_approved()
    b = w.ok(w.o.operational_bindings(w.rehearsal))['bindings']
    bad = w.keys.bound('operational', OPERATIONAL, b)
    bad['payload']['image_id'] = 'sha256:' + '0' * 64
    assert w.o.authorize(w.rehearsal, bad)['status'] == 'BLOCKED'
    r = w.o.authorize(w.rehearsal, w.keys.bound('rehearsal', OPERATIONAL, b))
    return dict(w.facts(), status=r['status'])


@scenario(dict(NOTHING, status='BLOCKED', state='AUTHORIZED'))
def expired_signature(w):
    w.to_approved()
    b = w.ok(w.o.operational_bindings(w.rehearsal))['bindings']
    assert w.o.authorize(w.rehearsal, w.keys.bound('operational', OPERATIONAL, b, age=400))['status'] == 'BLOCKED'
    # Consumed while valid, then really left to expire before activation.
    w.envelope = w.keys.bound('operational', OPERATIONAL, b, age=0, validity=30)
    w.ok(w.o.authorize(w.rehearsal, w.envelope))
    time.sleep(31)
    return dict(w.facts(), status=w.activate()['status'])


@scenario(dict(NOTHING, status='BLOCKED', state='AUTHORIZED', reason='authority_revoked', truncated='authority_revoked'))
def revoked_authority(w):
    """Revoked after authorization; truncating the list must not revive the key."""
    w.to_authorized()
    path = P.revocations / 'rec-authority-revocations.jsonl'
    original = path.read_bytes()
    head = provision.revoke(P.revocations, 'operational', w.a.operational_pin, 'compromise')['revocation_head']
    w.o = orch.Orchestrator(w.keys.authorities(head))
    r = w.activate()
    write(path, original)
    return dict(w.facts(), status=r['status'], reason=r['reason'], truncated=w.activate()['reason'])


@scenario(dict(DONE, status='BLOCKED'))
def replay(w):
    w.to_authorized()
    assert w.o.authorize(w.rehearsal, w.envelope)['status'] == 'BLOCKED'
    done = w.ok(w.activate())
    assert w.activate()['status'] == 'BLOCKED'
    evidence = w.keys.business(done)
    w.ok(w.o.commit(evidence))
    assert w.o.commit(evidence)['status'] == 'BLOCKED'
    ids = rec_ids()
    r = w.activate()
    assert rec_ids() == ids
    return dict(w.facts(), status=r['status'])


@scenario(dict(NOTHING, status='BLOCKED', reason='deployment_lock_busy', state='AUTHORIZED'))
def lock_busy(w):
    w.to_authorized()
    with exclusive_lock(P.lock):
        r = w.activate()
    return dict(w.facts(), status=r['status'], reason=r['reason'])


@scenario(dict(NOTHING, status='BLOCKED', state='AUTHORIZED'))
def concurrent_change(w):
    """A protected neighbour is restarted between authorization and activation."""
    w.to_authorized()
    docker('restart', '-t', '0', 'neighbour')
    w.protected = protected()
    return dict(w.facts(), status=w.activate()['status'])


@scenario(dict(BACK, status='BLOCKED', first='ROLLBACK_REQUIRED', outcome='TIMEOUT'))
def docker_timeout(w):
    """The Compose client times out although the daemon did complete the replacement."""
    w.to_authorized()

    def late(args, **kw):
        subprocess.run(args, **kw)
        raise subprocess.TimeoutExpired(args, kw['timeout'])
    w.o.run = lambda a: executor.execute(a, run=late)
    r = w.activate()
    first = w.state()
    w.o.run = executor.execute
    w.rolled_back()
    return dict(w.facts(), status=r['status'], first=first, outcome=r['outcome'])


@scenario(dict(BACK, status='BLOCKED', reason='readiness_failed'), target=DEAD)
def failed_container(w):
    w.to_authorized()
    r = w.activate()
    w.rolled_back()
    return dict(w.facts(), status=r['status'], reason=r['reason'])


@scenario(dict(BACK, status='BLOCKED', reason='readiness_failed'), target=UNREADY)
def readiness_failure(w):
    w.to_authorized()
    r = w.activate()
    w.rolled_back()
    return dict(w.facts(), status=r['status'], reason=r['reason'])


@scenario(dict(BACK, status='BLOCKED', reason='business_evidence_rejected'))
def business_failure(w):
    w.to_authorized()
    done = w.ok(w.activate())
    r = w.o.commit(w.keys.business(done, rbac_negative=False))
    w.ok(w.o.request_rollback('business_validation_failed'))
    w.rolled_back()
    return dict(w.facts(), status=r['status'], reason=r['reason'])


@scenario(dict(NOTHING, status='BLOCKED', reason='backup_failed'), key='')
def backup_failure(w):
    w.ok(w.o.prepare(TARGET))
    r = w.o.backup()
    return dict(w.facts(), status=r['status'], reason=r['reason'])


@scenario(dict(NOTHING, status='BLOCKED', reason='independent_restore_not_proven'))
def restore_failure(w):
    w.to_approved(restore='BLOCKED')
    r = w.o.operational_bindings(w.rehearsal)
    return dict(w.facts(), status=r['status'], reason=r['reason'])


@scenario(dict(NOTHING, state='ROLLED_BACK'))
def interrupt_before_replace(w):
    """Configuration installed, process killed before Compose."""
    w.to_authorized()
    w.crash('activation_authorization', die, w.activate)
    assert w.facts()['config'] == 'target', w.facts()
    assert w.activate()['status'] == 'BLOCKED'
    w.ok(w.o.request_rollback('runtime_failed'))
    w.rolled_back()
    return w.facts()


@scenario(BACK)
def interrupt_after_replace(w):
    w.to_authorized()
    w.crash('verifying_boundary', die, w.activate)
    assert w.state() == 'ACTIVATING' and w.activate()['status'] == 'BLOCKED'
    w.ok(w.o.request_rollback('runtime_failed'))
    w.rolled_back()
    return w.facts()


@scenario(BACK)
def interrupt_after_pointer(w):
    """Pointer already on the target; the byte-exact original must come back."""
    w.to_authorized()
    evidence = w.keys.business(w.ok(w.activate()))
    w.crash('close_commit', die, lambda: w.o.commit(evidence))
    assert w.facts()['pointer'] == 'target' and w.o.commit(evidence)['status'] == 'BLOCKED'
    w.ok(w.o.request_rollback('business_validation_failed'))
    w.rolled_back()
    assert (P.registry / 'active.json').read_bytes() == w.pointer
    return w.facts()


@scenario(DONE)
def interrupt_before_close(w):
    w.to_authorized()
    evidence = w.keys.business(w.ok(w.activate()))
    w.crash('close_commit', die, lambda: w.o.commit(evidence))
    assert w.state() == 'VERIFYING'
    w.ok(w.o.finalize(evidence))
    return w.facts()


@scenario(BACK)
def rollback_success(w):
    w.to_authorized()
    w.ok(w.activate())
    w.ok(w.o.request_rollback('business_validation_failed'))
    b = w.ok(w.o.rollback_bindings())['bindings']
    for bad in (w.keys.bound('business', ROLLBACK, b), w.keys.bound('operational', ROLLBACK, b, age=400),
                w.keys.bound('operational', ROLLBACK, dict(b, container_id='0' * 64))):
        assert w.o.rollback(bad)['reason'] == 'rollback_not_authorized'
    e = w.keys.bound('operational', ROLLBACK, b)
    done = w.ok(w.o.rollback(e))
    assert w.o.rollback(e)['reason'] == 'rollback_already_attempted'
    w.ok(w.o.close_rollback(w.keys.business(done)))
    facts = w.facts()
    w.ok(w.o.archive())
    return facts


@scenario(dict(status='BLOCKED', state='MANUAL_REQUIRED', runtime='target', pointer='source', config='target',
               reason='data_integrity'))
def rollback_blocked(w):
    """Durable rows vanished under the target: never start an older image on that volume."""
    w.to_authorized()
    w.ok(w.activate())
    cid, = rec_ids()
    w.ok(w.o.request_rollback('business_validation_failed'))
    envelope = w.rollback_envelope()
    docker('exec', cid, 'python', '-c', DELETE)
    r = w.o.rollback(envelope)
    facts = dict(w.facts(), status=r['status'], reason=r['reason'])
    docker('start', cid)
    docker('exec', cid, 'python', '-c', INSERT)
    return facts


@scenario(dict(status='BLOCKED', state='MANUAL_REQUIRED', reason='manual_required'))
def restart_after_interrupt(w):
    """Killed mid-replacement with the REC container lost: a restart must refuse to guess."""
    w.to_authorized()

    def lose(args):
        docker('rm', '-f', w.cid)
        os._exit(9)
    w.o.run = lose
    w.crash('HEALTH_TIMEOUT', 1, w.activate)
    w.o = orch.Orchestrator(w.a)
    assert w.activate()['status'] == 'BLOCKED'
    r = w.o.request_rollback('runtime_failed')
    assert w.o.archive()['status'] == 'BLOCKED'
    return dict(state=w.state(), status=r['status'], reason=r['reason'])


class KeyWorld(World):
    """Same deployment, with a registry sealed under a new backup key already prepared."""

    def __init__(self):
        super().__init__()
        done = self.ok(key_generations.prepare(NEW_KEY))
        self.prepared = done['generation'], done['anchor_sha256'], done['revision_id']
        self.before = self.files()
        self.r = rotation.Rotation(self.a)

    def files(self):
        return {str(p): p.read_bytes() for p in [*P.registry.rglob('*'), P.compose / orch.COMPOSE] if p.is_file()}

    def key_envelope(self, **options):
        self.ok(self.r.prepare(*self.prepared))
        return self.keys.bound('operational', KEY_ACTIVATE, self.ok(self.r.bindings())['bindings'], **options)

    def key_activated(self):
        return self.ok(self.r.activate(self.key_envelope()))

    def key_back(self, reason=None):
        if reason:
            self.ok(self.r.request_rollback(reason))
        bindings = self.ok(self.r.rollback_bindings())['bindings']
        self.ok(self.r.rollback(self.keys.bound('operational', KEY_ROLLBACK, bindings)))
        if self.files() != self.before:
            raise AssertionError('registry or configuration bytes not restored')

    def key_facts(self):
        name = {BACKUP_KEY: 'old', NEW_KEY: 'new'}.get
        ids = rec_ids()
        env = json.loads(docker('inspect', ids[0]))[0]['Config']['Env'] if len(ids) == 1 else []
        sealed = {key_generations.backup_key(p.read_bytes()) for p in P.registry.glob('*/compose.approved.json')}
        return dict(state=self.r.status().get('journal_state'), registry=name(*sealed) if len(sealed) == 1 else 'mixed',
                    config=name(key_generations.backup_key((P.compose / orch.COMPOSE).read_bytes())),
                    runtime=next((name(v.split('=', 1)[1]) for v in env if v.startswith('DSIG_BACKUP_KEY=')), None),
                    untouched=ids == [self.cid])


OLD_KEY = dict(registry='old', config='old', runtime='old')
KEY_DONE = dict(registry='new', config='new', runtime='new', state='COMMITTED', untouched=False)
KEY_NOTHING = dict(OLD_KEY, untouched=True)
KEY_BACK = dict(OLD_KEY, state='ROLLED_BACK', untouched=False)


def opened_by(path):
    found = []
    for name, key in (('old', BACKUP_KEY), ('new', NEW_KEY)):
        try:
            Fernet(key).decrypt(path.read_bytes())
            found.append(name)
        except InvalidToken:
            pass
    return found


@scenario(dict(KEY_DONE, archives=[['old'], ['new']], image_prepare='previous_transaction_not_archived',
               next_backup=['new'], old_key_again='key_already_retired'), kind=KeyWorld)
def key_nominal(w):
    """Rotate, close, then let the ordinary image transaction run on the registry left behind."""
    done = w.key_activated()
    blocked = w.o.prepare(TARGET)['reason']
    closed = w.ok(w.r.commit(w.keys.business(done)))
    facts, folder = w.key_facts(), K.backups / done['transaction_id']
    archives = [opened_by(folder / n) for n in ('archive.dsigbak', closed['archive'])]
    w.ok(w.r.archive())
    again = key_generations.prepare(BACKUP_KEY)['reason']
    w.ok(w.o.prepare(TARGET))
    w.ok(w.o.backup())
    exports = STATE / 'exports'
    private(exports)
    exported = exports / w.ok(w.o.export_backup(exports))['archive']
    w.ok(w.o.abort())
    return dict(facts, archives=archives, image_prepare=blocked, next_backup=opened_by(exported), old_key_again=again)


@scenario(dict(KEY_NOTHING, state='PREPARED', reasons=['not_authorized'] * 4), kind=KeyWorld)
def key_refused_signature(w):
    good = w.key_envelope()
    b = {k: v for k, v in good['payload'].items() if k in rotation.PATTERNS[KEY_ACTIVATE]}
    bad = [w.keys.bound('rehearsal', KEY_ACTIVATE, b), w.keys.bound('operational', KEY_ACTIVATE, b, age=400),
           w.keys.bound('operational', OPERATIONAL, b),
           w.keys.bound('operational', KEY_ACTIVATE, dict(b, container_id='0' * 64))]
    return dict(reasons=[w.r.activate(e)['reason'] for e in bad], **w.key_facts())


@scenario(dict(KEY_DONE, reasons=['unexpected_state'] * 3), kind=KeyWorld)
def key_replay(w):
    envelope = w.key_envelope()
    evidence = w.keys.business(w.ok(w.r.activate(envelope)))
    reasons = [w.r.activate(envelope)['reason']]
    w.ok(w.r.commit(evidence))
    ids = rec_ids()
    reasons += [w.r.commit(evidence)['reason'], w.r.activate(envelope)['reason']]
    assert rec_ids() == ids
    return dict(w.key_facts(), reasons=reasons)


def key_killed(w, name, owner, sides):
    envelope = w.key_envelope()
    w.crash(name, die, lambda: w.r.activate(envelope), owner=owner)
    w.r = rotation.Rotation(w.a)
    facts = w.key_facts()
    assert {k: facts[k] for k in sides} == sides and facts['state'] == 'ACTIVATING', facts
    assert w.r.activate(envelope)['reason'] == 'unexpected_state'
    w.key_back('runtime_failed')
    return w.key_facts()


@scenario(dict(KEY_NOTHING, state='ROLLED_BACK'), kind=KeyWorld)
def key_interrupt_after_configuration(w):
    return key_killed(w, 'exchange', rotation, dict(registry='old', config='new', runtime='old'))


@scenario(dict(KEY_NOTHING, state='ROLLED_BACK'), kind=KeyWorld)
def key_interrupt_after_registry(w):
    return key_killed(w, 'run', w.r, dict(registry='new', config='new', runtime='old'))


@scenario(KEY_BACK, kind=KeyWorld)
def key_interrupt_after_replace(w):
    return key_killed(w, 'wait_healthy', w.r, dict(registry='new', config='new', runtime='new'))


@scenario(dict(KEY_BACK, reason='replacement_timeout', first='ROLLBACK_REQUIRED'), kind=KeyWorld)
def key_docker_timeout(w):
    def late(args, **kw):
        subprocess.run(args, **kw)
        raise subprocess.TimeoutExpired(args, kw['timeout'])
    envelope = w.key_envelope()
    w.r.run = lambda a: executor.execute(a, run=late)
    reason = w.r.activate(envelope)['reason']
    w.r.run = executor.execute
    first = w.key_facts()['state']
    w.key_back()
    return dict(w.key_facts(), reason=reason, first=first)


@scenario(dict(KEY_BACK, reason='readiness_failed', first='ROLLBACK_REQUIRED'), kind=KeyWorld)
def key_failed_container(w):
    """The replacement container stops right after its creation."""
    def stopped(args):
        done = executor.execute(args)
        docker('kill', *rec_ids())
        return done
    envelope = w.key_envelope()
    w.r.run = stopped
    reason = w.r.activate(envelope)['reason']
    w.r.run = executor.execute
    first = w.key_facts()['state']
    w.key_back()
    return dict(w.key_facts(), reason=reason, first=first)


@scenario(dict(KEY_DONE, reason='business_evidence_rejected'), kind=KeyWorld)
def key_rollback_then_retry(w):
    """Refused by the business checks, rolled back, archived, then rotated with the same generation."""
    reason = w.r.commit(w.keys.business(w.key_activated(), rbac_negative=False))['reason']
    w.key_back('business_validation_failed')
    assert w.key_facts()['state'] == 'ROLLED_BACK'
    w.ok(w.r.archive())
    w.ok(w.r.commit(w.keys.business(w.key_activated())))
    return dict(w.key_facts(), reason=reason)


@scenario(dict(state='MANUAL_REQUIRED', reason='manual_required', archive='BLOCKED'), kind=KeyWorld)
def key_container_lost(w):
    """Killed mid-replacement with the REC container gone: nothing may be guessed."""
    def lose(args):
        docker('rm', '-f', w.cid)
        os._exit(9)
    envelope = w.key_envelope()
    w.crash('run', lose, lambda: w.r.activate(envelope), owner=w.r)
    w.r = rotation.Rotation(w.a)
    reason = w.r.request_rollback('runtime_failed')['reason']
    return dict(w.key_facts(), reason=reason, archive=w.r.archive()['status'])


def main(commit, only):
    if os.environ.get('DSIG_LAB') != 'private-daemon' or not Path('/.dockerenv').exists() or os.geteuid() != 0:
        raise SystemExit('disposable lab only')
    if docker('ps', '-aq') or docker('volume', 'ls', '-q'):
        raise SystemExit('the lab daemon must start empty')
    orch.HEALTH_TIMEOUT = rotation.HEALTH_TIMEOUT = 20
    docker('network', 'create', 'edge')
    docker('run', '-d', '--name', 'neighbour', '--network', 'edge', '--entrypoint', 'sleep', BASE, 'infinity')
    docker('create', '--name', 'dsig-prod-app-1', '--label', 'com.docker.compose.project=dsig-prod',
           '--label', 'com.docker.compose.service=app', '--entrypoint', 'sleep', BASE, '1')
    docker('volume', 'create', '--label', 'com.docker.compose.project=dsig-rec',
           '--label', 'com.docker.compose.volume=data', 'dsig-rec_dsig-data')
    results, kept, preserved = {}, True, True
    for name, (fn, expected, options) in SCENARIOS.items():
        if only and name not in only:
            continue
        started, observed, status = time.monotonic(), None, 'FAIL'
        try:
            options = dict(options)
            w = options.pop('kind', World)(**options)
            facts = fn(w)
            observed = {k: facts.get(k) for k in expected}
            same, row = protected() == w.protected, w.row()
            kept, preserved = kept and same, preserved and row
            if observed == expected and same and row:
                status = 'PASS'
            else:
                observed = dict(facts, protected_unchanged=same, volume_preserved=row)
        except Exception:
            kept = preserved = False
            observed = traceback.format_exc()[-1500:]
        results[name] = dict(status=status, expected=expected, observed=observed,
                             seconds=round(time.monotonic() - started, 1))
        print(name, status, results[name]['seconds'], file=sys.stderr, flush=True)
        if status != 'PASS':
            print(observed, file=sys.stderr, flush=True)
    ok = (set(results) == set(SCENARIOS) and kept and preserved
          and all(r['status'] == 'PASS' for r in results.values()))
    print(json.dumps(dict(schema_version=1, git_commit=commit, scope='rec_transaction_real_docker',
                          docker_version=docker('version', '--format', '{{.Server.Version}}'), scenarios=results,
                          protected_unchanged=kept, volume_preserved=preserved, synthetic_attestations=True,
                          status='PASS' if ok else 'BLOCKED', production_authorized=False), sort_keys=True, indent=2))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1], sys.argv[2:]))
