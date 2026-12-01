import configparser
import contextlib
import fcntl
import http.server
import io
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from collections import namedtuple
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

import rec_monitor_cycle as cycle
import rec_supervision_checks as checks
import test_rec_dynamic_monitor as dynamic_fixtures
from rec_dynamic_alert_policy import DEFER_SECONDS, FLAGS, RUNTIME, TOP
from rec_dynamic_monitor import flock_held, observed_lock, sample
from rec_operational_journal_contract import prepare, propose
from rec_operational_journal_storage import Storage
from rec_operational_orchestrator import ATTEMPT, ROLLBACK_ATTEMPT, Paths
from rec_registry_cli import exclusive_lock
from rec_transaction_journal import Journal

HOST = 'rec.example.test'
ROOT = Path(__file__).resolve().parent
NOW = 1_800_000_000
PATH_OPERATIONAL = ('AUTHORIZED','ACTIVATING','VERIFYING')


def temporary(case):
    temp=tempfile.TemporaryDirectory()
    case.addCleanup(temp.cleanup)
    root=Path(temp.name)
    root.chmod(0o700)
    return root


def certificate(root,name,days,trusted=True,host=HOST):
    key=ec.generate_private_key(ec.SECP256R1())
    subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,host)])
    end=datetime.now(timezone.utc)+timedelta(days=days,hours=1)
    cert=(x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(end-timedelta(days=90)).not_valid_after(end)
          .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]),False)
          .add_extension(x509.BasicConstraints(True,None),True).sign(key,hashes.SHA256()))
    path=root/name
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption())+cert.public_bytes(serialization.Encoding.PEM))
    context=ssl.create_default_context()
    if trusted:
        context.load_verify_locations(cadata=cert.public_bytes(serialization.Encoding.PEM).decode())
    return path,context


class TlsTests(unittest.TestCase):
    def check(self,days,*,trusted=True,host=HOST):
        path,client=certificate(temporary(self),'cert.pem',days,trusted,host)
        server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(path)
        self.sni=[]
        server.sni_callback=lambda sock,name,context:self.sni.append(name)
        with contextlib.closing(__import__('socket').create_server(('127.0.0.1',0))) as listener:
            def accept():
                with contextlib.suppress(OSError):
                    raw,_=listener.accept()
                    with raw,server.wrap_socket(raw,server_side=True) as tls:
                        tls.recv(1)
            thread=threading.Thread(target=accept)
            thread.start()
            try:
                return checks.tls_certificate(HOST,address='127.0.0.1',port=listener.getsockname()[1],context=client)
            finally:
                thread.join(10)

    def test_valid_with_sni(self):
        self.assertEqual(self.check(30),'PASS')
        self.assertEqual(self.sni,[HOST])

    def test_thresholds(self):
        self.assertEqual(self.check(20),'WARN')
        self.assertEqual(self.check(6),'FAIL')

    def test_expired(self):
        self.assertEqual(self.check(-2),'FAIL')

    def test_untrusted(self):
        self.assertEqual(self.check(30,trusted=False),'FAIL')

    def test_wrong_name(self):
        self.assertEqual(self.check(30,host='other.example.test'),'FAIL')

    def test_unreachable_is_unknown(self):
        with contextlib.closing(__import__('socket').create_server(('127.0.0.1',0))) as s:
            port=s.getsockname()[1]
        self.assertEqual(checks.probe(lambda:checks.tls_certificate(HOST,address='127.0.0.1',port=port)),'UNKNOWN')

    def test_silent_server_is_bounded(self):
        with contextlib.closing(__import__('socket').create_server(('127.0.0.1',0))) as s:
            start=time.monotonic()
            result=checks.probe(lambda:checks.tls_certificate(HOST,address='127.0.0.1',port=s.getsockname()[1]),1)
        self.assertEqual(result,'UNKNOWN')
        self.assertLess(time.monotonic()-start,5)


class HttpTests(unittest.TestCase):
    def check(self,status,body):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status)
                if status==302:
                    self.send_header('Location','/api/ready')
                self.end_headers()
                self.wfile.write(body)
            def log_message(self,*_): pass
        server=http.server.HTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            return checks.http_status('ready','ready',server.server_address)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_matrix(self):
        self.assertEqual(self.check(200,b'{"status":"ready"}'),'PASS')
        for status,body in ((503,b'{"status":"unavailable"}'),(200,b'{"status":"ok"}'),(200,b'x'),
                            (200,b'[]'),(302,b'{"status":"ready"}')):
            with self.subTest(status=status,body=body):
                self.assertEqual(self.check(status,body),'FAIL')

    def test_down(self):
        with contextlib.closing(__import__('socket').create_server(('127.0.0.1',0))) as s:
            address=s.getsockname()
        self.assertEqual(checks.http_status('health','ok',address),'FAIL')


class HostTests(unittest.TestCase):
    def test_disk_and_inodes(self):
        Info=namedtuple('Info','f_bavail f_blocks f_favail f_files')
        for free,expected in ((50,'PASS'),(14,'WARN'),(7,'FAIL')):
            self.assertEqual(checks.disk_space(('a',),lambda p:Info(free,100,0,0)),expected)
            self.assertEqual(checks.disk_inodes(('a',),lambda p:Info(0,1,free,100)),expected)
        self.assertEqual(checks.disk_inodes(('a',),lambda p:Info(1,1,0,0)),'PASS')
        self.assertEqual(checks.disk_space(('a','b'),lambda p:Info(90 if p=='a' else 1,100,0,0)),'FAIL')
        self.assertEqual(checks.probe(lambda:checks.disk_space(('/nonexistent',))),'UNKNOWN')

    def test_memory_and_load(self):
        root=temporary(self)
        for available,expected in ((50,'PASS'),(14,'WARN'),(6,'FAIL')):
            (root/'m').write_text('MemTotal: 100 kB\nMemAvailable: %d kB\n' % available)
            self.assertEqual(checks.memory(root/'m'),expected)
        for load,expected in (('1.0','PASS'),('3.0','WARN'),('6.0','FAIL')):
            (root/'l').write_text('9 '+load+' 1 1/2 3\n')
            self.assertEqual(checks.cpu_load(root/'l',lambda:2),expected)
        self.assertEqual(checks.probe(lambda:checks.memory(root/'absent')),'UNKNOWN')
        self.assertEqual(checks.probe(lambda:checks.cpu_load(root/'absent')),'UNKNOWN')

    def test_real_host_probes(self):
        for value in (checks.memory(),checks.cpu_load(),checks.disk_space(('/',)),checks.disk_inodes(('/',))):
            self.assertIn(value,('PASS','WARN','FAIL'))

    def test_backup_local(self):
        root=temporary(self)
        self.assertEqual(checks.backup_local(root),'FAIL')
        archive=root/'dsig-rec-20261201T021500Z.dsigbak'
        archive.write_bytes(b'x')
        archive.chmod(0o600)
        self.assertEqual(checks.backup_local(root),'PASS')
        self.assertEqual(checks.backup_local(root,now=lambda:time.time()+27*3600),'FAIL')

    def test_remote_receipt(self):
        import rec_b2
        root=temporary(self)
        backups,proofs=root/'b',root/'p'
        backups.mkdir(mode=0o700)
        proofs.mkdir(mode=0o700)
        now=datetime(2026,12,1,5,tzinfo=timezone.utc)
        self.assertEqual(checks.backup_remote(backups,proofs,now),'FAIL')
        archive=backups/'dsig-rec-20261201T021500Z.dsigbak'
        archive.write_bytes(b'synthetic')
        archive.chmod(0o600)
        self.assertEqual(checks.backup_remote(backups,proofs,now),'FAIL')
        rec_b2.write_proof(proofs,archive.name,rec_b2.sha256(archive))
        stamp=now.replace(hour=3,minute=10).timestamp()
        os.utime(rec_b2.proof_path(proofs,archive.name),(stamp,stamp))
        self.assertEqual(checks.backup_remote(backups,proofs,now),'PASS')
        self.assertEqual(checks.backup_remote(backups,proofs,now+timedelta(days=1)),'FAIL')

    def test_units(self):
        state={'ActiveState':'active','Result':'success'}
        self.assertEqual(checks.backup_units(lambda u,k:state[k]),'PASS')
        for key in state:
            self.assertEqual(checks.backup_units(lambda u,k:'failed' if k==key else state[k]),'FAIL')
        self.assertEqual(checks.probe(lambda:checks.backup_units(Mock(side_effect=OSError))),'UNKNOWN')

    def test_residue(self):
        root=temporary(self)
        self.assertEqual(checks.backup_residue(root),'PASS')
        (root/'.partial.abcdefgh').touch(mode=0o600)
        self.assertEqual(checks.backup_residue(root),'PASS')
        self.assertEqual(checks.backup_residue(root,now=lambda:time.time()+7200),'WARN')
        self.assertEqual(checks.probe(lambda:checks.backup_residue(root/'absent')),'UNKNOWN')

    def test_probe_is_fail_closed(self):
        for function in (Mock(side_effect=RuntimeError('secret')),lambda:None,lambda:True,lambda:'OK',lambda:[]):
            self.assertEqual(checks.probe(function),'UNKNOWN')

    def test_deadline(self):
        start=time.monotonic()
        self.assertEqual(checks.probe(lambda:time.sleep(20) or 'PASS',0.2),'UNKNOWN')
        self.assertLess(time.monotonic()-start,5)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        root=temporary(self)
        self.paths=Paths(journal=root/'rehearsal',operational=root/'operational')
        self.paths.journal.mkdir(mode=0o700)
        self.paths.operational.mkdir(mode=0o700)

    def run_check(self,**kw):
        return checks.transaction(self.paths,owner=os.getuid(),**kw)

    def operational(self,*states):
        record=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        with Storage(self.paths.operational,owner=os.getuid()) as storage:
            storage.create(record)
            for state in states:
                record=storage.advance(transaction_id='a'*32,expected_head=record['head'],state=state,evidence_sha256='e'*64)

    def test_none(self):
        self.assertEqual(self.run_check(),'PASS')

    def test_stuck_states(self):
        for tail in ((),('VERIFYING',),('ROLLBACK_REQUIRED',),('MANUAL_REQUIRED',)):
            with self.subTest(tail=tail):
                self.setUp()
                self.operational('AUTHORIZED','ACTIVATING',*tail)
                self.assertEqual(self.run_check(),'FAIL')
                self.assertEqual(self.run_check(in_deployment=True),'FAIL' if 'MANUAL_REQUIRED' in tail else 'PASS')

    def test_pending_and_closed_warn(self):
        for states in ((),('AUTHORIZED',),('ABORTED',),(*PATH_OPERATIONAL,'COMMITTED'),
                       ('AUTHORIZED','ACTIVATING','ROLLBACK_REQUIRED','ROLLED_BACK')):
            with self.subTest(states=states):
                self.setUp()
                self.operational(*states)
                self.assertEqual(self.run_check(),'WARN')

    def test_attempt_markers(self):
        for name in (ATTEMPT,ROLLBACK_ATTEMPT):
            with self.subTest(name=name):
                self.setUp()
                self.operational('AUTHORIZED')
                (self.paths.operational/name).write_text('{}')
                self.assertEqual(self.run_check(),'FAIL')

    def test_orphan_attempt(self):
        (self.paths.operational/ATTEMPT).write_text('{}')
        self.assertEqual(self.run_check(),'FAIL')

    def test_rehearsal_stuck(self):
        with Journal(self.paths.journal,owner=os.getuid()) as log:
            record=log.prepare('b'*40,'c'*40,'e'*64)
            self.assertEqual(self.run_check(),'WARN')
            for state in ('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'):
                record=log.advance(record['transaction_id'],record['head'],state,'e'*64)
        self.assertEqual(self.run_check(),'FAIL')

    def test_unreadable_is_unknown(self):
        path=self.paths.operational/'operational-contract.json'
        path.write_text('{}')
        path.chmod(0o600)
        self.assertEqual(checks.probe(self.run_check),'UNKNOWN')
        path.unlink()
        self.paths.operational.rmdir()
        self.assertEqual(checks.probe(self.run_check),'UNKNOWN')
        self.assertEqual(checks.probe(lambda:self.run_check(in_deployment=True)),'UNKNOWN')


class LockTests(unittest.TestCase):
    def setUp(self):
        self.path=temporary(self)/'global.lock'
        self.path.touch(mode=0o600)

    def test_never_blocks_a_deployment(self):
        with observed_lock(self.path,os.getuid()):
            with exclusive_lock(self.path,os.getuid()):
                pass

    def test_busy_in_another_process(self):
        code='import fcntl,sys\nf=open(sys.argv[1],"r+")\nfcntl.flock(f,fcntl.LOCK_EX)\nprint("held",flush=True)\nsys.stdin.read()'
        with subprocess.Popen([sys.executable,'-c',code,str(self.path)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as process:
            self.assertEqual(process.stdout.readline().strip(),b'held')
            self.assertTrue(flock_held(self.path.stat()))
            with self.assertRaises(BlockingIOError):
                with observed_lock(self.path,os.getuid()):
                    self.fail('must not observe')
            process.stdin.close()
        self.assertFalse(flock_held(self.path.stat()))

    def test_deployment_started_during_observation(self):
        with open(self.path,'r+') as stream:
            with self.assertRaises(BlockingIOError):
                with observed_lock(self.path,os.getuid()):
                    fcntl.flock(stream,fcntl.LOCK_EX)

    def test_unsafe_or_unreadable(self):
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            observed_lock(self.path,os.getuid()).__enter__()
        self.path.unlink()
        with self.assertRaises(OSError):
            observed_lock(self.path,os.getuid()).__enter__()


class RealSampleTests(unittest.TestCase):
    """The genuine sampler on a real temporary registry, with the lock-free guard."""
    def setUp(self):
        self.fixture=dynamic_fixtures.DynamicMonitorTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def observe(self):
        f=self.fixture
        return sample(registry=f.registry.root,lock=f.lock,canonical_path=f.config,journal_path=f.journal,
                      owner=os.getuid(),invoke=f.runtime.invoke,guard=observed_lock)

    def failed(self):
        values,_=checks.collect(observe=self.observe,previous_heartbeat=None,deferred_since=None,now=NOW,
                                probes=dict.fromkeys(PROBED,lambda:'PASS'))
        return checks.failures(values)

    def test_healthy(self):
        self.assertEqual(self.failed(),[])

    def test_image_drift(self):
        self.fixture.runtime.rec['Image']='sha256:'+'1'*64
        self.assertEqual(self.failed(),['drift.runtime.identity:fail'])

    def test_compose_drift(self):
        self.fixture.config.write_bytes(b'{}')
        self.assertIn('drift.canonical_file:fail',self.failed())

    def test_container_replaced_during_observation(self):
        self.fixture.runtime.replace=True
        self.assertEqual(self.failed(),['drift.runtime.stable_identity:fail'])

    def test_registry_unreadable(self):
        (self.fixture.registry.root/'active.json').unlink()
        self.assertEqual(self.failed(),['observation:unknown'])

    def test_lock_file_missing(self):
        self.fixture.lock.unlink()
        self.assertEqual(self.failed(),['observation:unknown'])

    def test_busy(self):
        with exclusive_lock(self.fixture.lock,os.getuid()):
            self.assertEqual(self.observe()['status'],'DEFERRED')
            self.assertEqual(self.failed(),[])


PROBED = ('service_health','service_readiness','cpu_load','memory','disk_space','disk_inodes','backup_local',
          'backup_remote_receipt','backup_units','backup_residue','tls_certificate','transaction')


class SupervisionTests(unittest.TestCase):
    def setUp(self):
        self.root=temporary(self)
        self.state=self.root/'state'
        self.state.mkdir(mode=0o700)
        self.secret=self.root/'credentials.json'
        self.secret.write_text(json.dumps(dict(token='synthetic-token',chat_id='123')))
        self.secret.chmod(0o600)
        self.report=dict(status='PASS',scope='dynamic_rec_monitor',checks=dict.fromkeys(TOP,True),
                         runtime_checks=dict.fromkeys(RUNTIME,True),**FLAGS)
        self.values=dict.fromkeys(PROBED,'PASS')
        self.transport=Mock(return_value=True)
        self.now=NOW

    def gate(self,state):
        report=dict(self.report,journal_state=state)
        with patch('rec_operations_health.check_b2',return_value=('PASS','20261201')):
            return cycle.gate_report(state=self.state,owner=os.getuid(),observe=lambda:report,clock=lambda:self.now)

    def test_gate_report_allows_only_the_prepared_transaction(self):
        self.values['transaction']='WARN'
        self.run_cycle()
        before={p.name:p.read_bytes() for p in self.state.iterdir()}
        self.assertEqual(self.gate('BACKUP_VERIFIED')['health']['status'],'PASS')
        self.assertEqual(self.gate('NONE')['health']['status'],'FAIL')
        self.assertEqual(self.gate('AUTHORIZED')['health']['status'],'FAIL')
        self.report['status']='FAIL'
        self.assertEqual(self.gate('BACKUP_VERIFIED')['health']['status'],'FAIL')
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.state.iterdir()})

    def test_gate_report_keeps_every_other_incident(self):
        for values in (dict(transaction='FAIL'),dict(transaction='WARN',memory='FAIL')):
            self.values.update(dict.fromkeys(PROBED,'PASS'),**values)
            self.run_cycle()
            self.assertEqual(self.gate('PREPARED')['health']['checks']['monitor_checks'],'FAIL')

    def run_cycle(self,notify=True,step=60):
        result=cycle.supervise(notify=notify,state=self.state,credential_path=self.secret,owner=os.getuid(),
            observe=lambda:self.report,transport=self.transport,clock=lambda:self.now,
            probes={n:(lambda n=n:self.values[n]) for n in PROBED})
        for flag in FLAGS:
            self.assertIs(result[flag],False)
        self.now+=step
        return result

    def messages(self):
        return [call.args[2] for call in self.transport.call_args_list]

    def busy(self):
        self.report=dict(self.report,status='DEFERRED',reason='deployment_lock_busy')

    def test_healthy(self):
        result=self.run_cycle()
        self.assertEqual((result['status'],result['cycle_completed']),('PASS',True))
        self.transport.assert_not_called()

    def test_every_probe_alerts_at_every_level(self):
        for name in PROBED:
            for level in checks.LEVELS:
                with self.subTest(name=name,level=level):
                    self.values=dict.fromkeys(PROBED,'PASS')
                    self.run_cycle()
                    self.transport.reset_mock()
                    self.values[name]=level
                    result=self.run_cycle()
                    self.assertEqual((result['status'],result['event'],result['delivery']),('FAIL','OPEN','NONE'))
                    self.assertEqual(result['failed'],[name+':'+level.lower()])
                    self.assertEqual(len(self.messages()),1)
                    self.assertIn(name+':'+level.lower(),self.messages()[0])

    def test_every_drift_check_alerts(self):
        for name in checks.DRIFT:
            with self.subTest(name=name):
                group,key=('runtime_checks',name[8:]) if name.startswith('runtime.') else ('checks',name)
                self.report=dict(self.report,status='FAIL',**{group:dict(self.report[group],**{key:False})})
                self.assertIn('drift.'+name+':fail',self.run_cycle()['failed'])
                self.report=dict(self.report,status='PASS',checks=dict.fromkeys(TOP,True),
                                 runtime_checks=dict.fromkeys(RUNTIME,True))

    def test_unusable_observation(self):
        for report in ({},None,[],dict(status='FAIL',reason='observation_failed',checks={},runtime_checks={}),
                       dict(status='DEFERRED',reason='other'),dict(status='PASS',scope='dynamic_rec_monitor')):
            with self.subTest(report=report):
                self.report=report
                self.assertEqual(self.run_cycle()['failed'],['observation:unknown'])

    def test_partial_observation_is_not_healthy(self):
        self.report=dict(self.report,runtime_checks={})
        self.assertEqual(len(self.run_cycle()['failed']),len(RUNTIME))

    def test_deduplication_reminder_change_recovery(self):
        self.values['memory']='WARN'
        self.assertEqual(self.run_cycle()['event'],'OPEN')
        for _ in range(5):
            self.assertEqual(self.run_cycle()['event'],'NONE')
        self.now=NOW+3600
        # The jump is itself an interruption of the supervision.
        self.assertEqual(self.run_cycle()['failed'],['memory:warn','supervision_gap:warn'])
        self.assertEqual(self.run_cycle()['event'],'CHANGED')
        self.assertEqual(len(self.messages()),3)
        for _ in range(60):
            self.run_cycle()
        self.assertEqual(len(self.messages()),4)
        self.assertIn('REMINDER',self.messages()[-1])
        self.values['memory']='FAIL'
        self.assertEqual(self.run_cycle()['event'],'CHANGED')
        self.values['memory']='PASS'
        result=self.run_cycle()
        self.assertEqual((result['status'],result['event']),('PASS','RECOVERED'))
        self.assertIn('supervision rétablie',self.messages()[-1])
        self.assertEqual(self.run_cycle()['event'],'NONE')
        self.assertEqual(len(self.messages()),6)

    def test_lock_busy_is_not_an_incident(self):
        self.busy()
        self.values.update(service_health='FAIL',service_readiness='FAIL')
        result=self.run_cycle()
        self.assertEqual((result['status'],result['event']),('DEFERRED','NONE'))
        self.assertEqual(result['checks']['service_health'],'IN_DEPLOYMENT')
        self.transport.assert_not_called()

    def test_host_checks_still_alert_during_deployment(self):
        self.busy()
        self.values['disk_space']='FAIL'
        self.assertEqual(self.run_cycle()['failed'],['disk_space:fail'])

    def test_deployment_does_not_close_an_open_incident(self):
        self.values['service_health']='FAIL'
        self.run_cycle()
        self.busy()
        self.assertEqual(self.run_cycle()['event'],'NONE')

    def test_prolonged_lock_alerts(self):
        self.busy()
        start=self.now
        while self.now-start<DEFER_SECONDS:
            self.assertEqual(self.run_cycle()['failed'],[])
        self.values['service_health']='FAIL'
        self.assertEqual(self.run_cycle()['failed'],['deployment_lock:fail','observation:unknown','service_health:fail'])

    def test_transport_failure_retries_then_reports_broken_alert_path(self):
        self.transport.return_value=False
        self.values['memory']='FAIL'
        result=self.run_cycle()
        self.assertEqual((result['delivery'],result['cycle_completed']),('RETRY',True))
        for _ in range(16):
            result=self.run_cycle()
        self.assertEqual(result['outbox']['pending_age'],'FAIL')
        self.assertFalse(result['cycle_completed'])
        self.transport.return_value=True
        self.now+=400
        self.assertEqual(self.run_cycle()['outbox']['pending_age'],'PASS')

    def test_truthy_transport_is_not_acceptance(self):
        self.transport.return_value=1
        self.values['memory']='FAIL'
        self.assertEqual(self.run_cycle()['delivery'],'RETRY')

    def test_missing_credentials(self):
        self.secret.unlink()
        self.values['memory']='FAIL'
        self.assertEqual(self.run_cycle()['delivery'],'RETRY')
        self.transport.assert_not_called()

    def test_redaction(self):
        self.transport.side_effect=OSError('synthetic-token')
        self.report=dict(self.report,status='FAIL',active_release='private',extra='alice@example.org')
        self.values['memory']='FAIL'
        result=json.dumps(self.run_cycle())
        for secret in ('synthetic-token','alice','private','123"'):
            self.assertNotIn(secret,result)

    def test_no_state_in_dry_run(self):
        self.values['memory']='FAIL'
        result=self.run_cycle(notify=False)
        self.assertEqual((result['status'],result['delivery']),('FAIL','DRY_RUN'))
        self.assertEqual(os.listdir(self.state),[])
        self.transport.assert_not_called()

    def test_clock_regression_fails_closed(self):
        self.run_cycle()
        self.now=NOW-100
        result=self.run_cycle()
        self.assertFalse(result['cycle_completed'])
        self.assertEqual(result['error'],'ValueError')

    def test_corrupted_outbox(self):
        self.run_cycle()
        (self.state/'outbox.sqlite3').write_bytes(b'x'*8192)
        before=(self.state/'heartbeat.json').read_bytes()
        self.assertFalse(self.run_cycle()['cycle_completed'])
        self.assertEqual((self.state/'heartbeat.json').read_bytes(),before)

    def test_unsafe_state_directory(self):
        self.state.chmod(0o755)
        self.assertFalse(self.run_cycle()['cycle_completed'])

    def deadman(self):
        return cycle.deadman(state=self.state,owner=os.getuid(),clock=lambda:self.now)

    def test_deadman(self):
        self.assertEqual(self.deadman()['reason'],'heartbeat_missing')
        self.run_cycle()
        self.assertEqual(self.deadman()['status'],'PASS')
        self.now+=601
        self.assertEqual(self.deadman()['reason'],'heartbeat_stale')
        self.now=NOW-3600
        self.assertEqual(self.deadman()['status'],'FAIL')
        (self.state/'heartbeat.json').write_text('{}')
        self.assertEqual(self.deadman()['reason'],'heartbeat_unreadable')
        self.state=self.root/'absent'
        self.assertEqual(self.deadman()['status'],'FAIL')

    def test_supervision_gap_alerts_then_recovers(self):
        self.run_cycle(step=3600)
        self.assertEqual(self.run_cycle()['failed'],['supervision_gap:warn'])
        self.assertEqual(self.run_cycle()['event'],'RECOVERED')

    def test_corrupt_heartbeat_alerts(self):
        self.run_cycle()
        (self.state/'heartbeat.json').write_text('{}')
        self.assertEqual(self.run_cycle()['failed'],['supervision_gap:unknown'])

    def test_incomplete_report_rejected(self):
        with self.assertRaises(ValueError):
            checks.failures({'memory':'PASS'})

    def test_default_run_needs_no_injected_dependency(self):
        # The genuine default wiring on a machine without REC: everything unknown, nothing healthy.
        result=cycle.supervise(owner=os.getuid(),probes={'tls_certificate':lambda:'UNKNOWN'})
        self.assertNotIn('error',result)
        self.assertEqual(result['status'],'FAIL')
        self.assertIn('observation:unknown',result['failed'])
        self.assertIn('transaction:unknown',result['failed'])


class CliTests(unittest.TestCase):
    def call(self,argv,**kw):
        with patch('os.geteuid',return_value=0),contextlib.redirect_stdout(io.StringIO()) as out:
            with patch.multiple(cycle,**kw):
                code=cycle.main(argv)
        self.assertEqual(out.getvalue().count('\n'),1)
        return code,json.loads(out.getvalue())

    def test_unit_fails_only_when_supervision_is_broken(self):
        for completed in (True,False):
            fake=Mock(return_value=dict(status='FAIL',cycle_completed=completed))
            self.assertEqual(self.call(['--supervise','--notify'],supervise=fake)[0],0 if completed else 1)

    def test_dry_run_exit_is_health(self):
        for status,code in (('PASS',0),('FAIL',1),('DEFERRED',75)):
            self.assertEqual(self.call(['--supervise'],supervise=Mock(return_value=dict(status=status)))[0],code)

    def test_deadman_exit(self):
        for status,code in (('PASS',0),('FAIL',1)):
            self.assertEqual(self.call(['--deadman'],deadman=Mock(return_value=dict(status=status)))[0],code)

    def test_exclusive(self):
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            cycle.main(['--deadman','--notify'])

    def test_root_required(self):
        with patch('os.geteuid',return_value=1000),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cycle.main(['--supervise','--notify']),1)


class StagingTests(unittest.TestCase):
    def unit(self,name):
        parser=configparser.ConfigParser(interpolation=None,strict=False)
        parser.optionxform=str
        self.assertTrue(parser.read(ROOT/'deploy'/'systemd'/name))
        return parser

    def test_hardening(self):
        for name in ('dsig-rec-supervision','dsig-rec-supervision-deadman'):
            service=self.unit(name+'.service')['Service']
            for key,value in dict(ProtectSystem='strict',NoNewPrivileges='yes',PrivateTmp='yes',UMask='0077',
                    CapabilityBoundingSet='CAP_DAC_READ_SEARCH',StateDirectoryMode='0700',Type='oneshot',
                    StateDirectory='dsig-rec-supervision').items():
                self.assertEqual(service[key],value)
            self.assertNotIn('ReadWritePaths',service)
            self.assertIn('TimeoutStartSec',service)

    def test_failure_path_is_independent_and_allowlisted(self):
        allowed=(ROOT/'scripts'/'notify-rec.py').read_text()
        for name in ('dsig-rec-supervision.service','dsig-rec-supervision-deadman.service'):
            self.assertEqual(self.unit(name)['Unit']['OnFailure'],'dsig-rec-alert@%n.service')
            self.assertIn("'"+name+"'",allowed)

    def test_timers(self):
        for name in ('dsig-rec-supervision','dsig-rec-supervision-deadman'):
            self.assertEqual(self.unit(name+'.timer')['Timer']['Unit'],name+'.service')

    def test_documented_install_set_is_self_sufficient(self):
        """Exactly what the procedure copies must import in isolated mode, as the unit does."""
        root=temporary(self)
        (root/'scripts').mkdir()
        for path in ROOT.glob('*.py'):
            if not path.name.startswith('test_'):
                (root/path.name).write_bytes(path.read_bytes())
        for name in ('rec_alert_outbox.py','rec_incident_state.py','rec_operations_health.py','rec_b2.py','monitor-rec.py'):
            (root/'scripts'/name).write_bytes((ROOT/'scripts'/name).read_bytes())
        code=('import sys;sys.path.insert(0,sys.argv[1]);import rec_monitor_cycle,os;'
              'import rec_operations_health,rec_alert_outbox,rec_operational_orchestrator;'
              'r=rec_monitor_cycle.supervise(owner=os.getuid(),probes={"tls_certificate":lambda:"UNKNOWN"});'
              'assert "error" not in r,r')
        done=subprocess.run([sys.executable,'-I','-B','-c',code,str(root)],cwd='/',capture_output=True,text=True)
        self.assertEqual((done.returncode,done.stderr),(0,''))

    def test_catalogue_documented(self):
        text=(ROOT/'docs'/'REC_SUPERVISION.md').read_text(encoding='utf-8')
        for name in checks.HOST:
            self.assertIn('`'+name+'`',text)
        for name in ('rec_alert_outbox.py','rec_incident_state.py','rec_operations_health.py','rec_b2.py','monitor-rec.py'):
            self.assertIn(name,text)

    def test_no_remediation(self):
        source=(ROOT/'rec_supervision_checks.py').read_text()
        self.assertIsNone(re.search(r"'(restart|start|stop|kill|rm|prune|up|down)'",source))
        self.assertNotIn('flock(',source)


if __name__=='__main__':
    unittest.main()
