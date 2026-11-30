import base64
import hashlib
import inspect
import subprocess
import unittest
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import rec_operational_cli as cli
from prod_authorization import canonical
from rec_operational_executor import classify, execute, stop_command, ENVIRONMENT, TIMEOUTS
from rec_operational_orchestrator import Authorities, Orchestrator
from rec_operational_volume_probe import compare
from rec_replacement_runner_fixture import COMMAND
from rec_rollback_approval import PURPOSE, verify


class ExecutorTests(unittest.TestCase):
    def test_only_two_shapes(self):
        cid = 'a' * 64
        self.assertEqual(classify(list(COMMAND)), 'replace')
        self.assertEqual(classify(stop_command(cid)), 'stop')
        base = list(COMMAND)
        rejected = [base + ['other'], base[:-1], base[:-1] + ['other'], base[:-1] + ['--volumes', 'dsig'],
                    [a if a != 'up' else 'down' for a in base], [a if a != 'dsig-rec' else 'dsig-prod' for a in base],
                    ['docker', *base[1:]], tuple(base), ' '.join(base), [], None, stop_command('dsig-rec-dsig-1'),
                    stop_command('a' * 12), stop_command(cid) + ['b' * 64], stop_command(cid + '\n'),
                    ['/usr/bin/docker', 'container', 'rm', '-f', '-v', cid],
                    ['/usr/bin/docker', 'system', 'prune', '-a'], ['/usr/bin/docker', 'volume', 'prune']]
        for args in rejected:
            with self.assertRaises(ValueError, msg=args):
                execute(args, run=lambda *_, **__: self.fail('executed'))

    def test_bounded_without_shell_or_inherited_environment(self):
        seen = []

        def run(args, **kw):
            seen.append((args, kw))
            return subprocess.CompletedProcess(args, 0)
        self.assertEqual(execute(list(COMMAND), run=run)['outcome'], 'COMPLETED')
        (args, kw), = seen
        self.assertEqual((args, kw['env'], kw['timeout']), (list(COMMAND), ENVIRONMENT, TIMEOUTS['replace']))
        self.assertNotIn('shell', kw)

    def test_errors_are_ambiguous_and_never_retried(self):
        for error, outcome in ((subprocess.TimeoutExpired('x', 1), 'TIMEOUT'), (OSError(), 'NOT_STARTED')):
            calls = []

            def run(*_, **__):
                calls.append(1)
                raise error
            r = execute(list(COMMAND), run=run)
            self.assertEqual((r['outcome'], r['ambiguous'], r['automatic_retry'], len(calls)), (outcome, True, False, 1))
        r = execute(list(COMMAND), run=lambda a, **k: subprocess.CompletedProcess(a, 1))
        self.assertEqual((r['outcome'], r['ambiguous']), ('FAILED', True))


class RollbackApprovalTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.pin = hashlib.sha256(self.public).hexdigest()
        self.expected = dict(transaction_id='1' * 32, source='a' * 40, target='b' * 40,
                             source_image_id='sha256:' + 'c' * 64, target_image_id='sha256:' + 'd' * 64,
                             journal_head='2' * 64, container_id='3' * 64, source_config_sha256='4' * 64,
                             target_config_sha256='5' * 64, volume_sha256='6' * 64, nonce='7' * 64)

    def envelope(self, issued=-1, validity=600, **changes):
        now = datetime.now(timezone.utc) + timedelta(seconds=issued)
        p = dict(self.expected, schema=1, purpose=PURPOSE, environment='REC', issued_at=now.strftime('%Y-%m-%dT%H:%M:%SZ'),
                 expires_at=(now + timedelta(seconds=validity)).strftime('%Y-%m-%dT%H:%M:%SZ'))
        p.update(changes)
        return dict(payload=p, signature=base64.b64encode(self.key.sign(canonical(p))).decode())

    def status(self, envelope, **kw):
        return verify(envelope, self.public, **dict(dict(approved_pin=self.pin, rehearsal_pin='9' * 64,
                                                         expected=self.expected), **kw))['status']

    def test_valid(self):
        self.assertEqual(self.status(self.envelope()), 'PASS')

    def test_rejected(self):
        tampered = self.envelope()
        tampered['payload']['container_id'] = '8' * 64
        cases = [self.envelope(issued=-601), self.envelope(issued=60), self.envelope(validity=601),
                 self.envelope(environment='PROD'), self.envelope(schema=True), self.envelope(extra=1),
                 self.envelope(purpose='DSIG-REC-OPERATIONAL-PROMOTION-V1'), tampered, {}, None]
        cases += [self.envelope(**{k: 'e' * len(v) if not v.startswith('sha256:') else 'sha256:' + 'e' * 64})
                  for k, v in self.expected.items()]
        for e in cases:
            self.assertEqual(self.status(e), 'FAIL', e)
        self.assertEqual(self.status(self.envelope(), approved_pin='0' * 64), 'FAIL')
        self.assertEqual(self.status(self.envelope(), rehearsal_pin=self.pin), 'FAIL')


class DataComparisonTests(unittest.TestCase):
    def data(self, **tables):
        base = dict(requests=3, sessions=2)
        base.update(tables)
        return dict(integrity=True, foreign_keys=True, tables={
            k: dict(rows=v, columns=['id']) for k, v in base.items() if v is not None})

    def test_additive_changes_only(self):
        self.assertTrue(compare(self.data(), self.data(requests=4, sessions=0, extra=0)))
        for after in (self.data(requests=2), self.data(requests=None), dict(self.data(), integrity=False),
                      dict(self.data(), foreign_keys=False), dict(self.data(), tables={}), {}, None):
            self.assertFalse(compare(self.data(), after))

    def test_lost_column(self):
        before = self.data()
        before['tables']['requests']['columns'] = ['id', 'nom']
        self.assertFalse(compare(before, self.data()))


class InterfaceTests(unittest.TestCase):
    def test_authorities_must_be_distinct(self):
        keys = [bytes([i]) * 32 for i in range(3)]
        pins = [hashlib.sha256(k).hexdigest() for k in keys]
        Authorities(keys[0], pins[0], keys[1], pins[1], keys[2], pins[2], '0' * 64)
        for args in ((keys[0], pins[0], keys[0], pins[0], keys[2], pins[2], '0' * 64),
                     (keys[0], pins[1], keys[1], pins[0], keys[2], pins[2], '0' * 64)):
            with self.assertRaises(ValueError):
                Authorities(*args)

    def test_every_cli_phase_exists(self):
        choices = next(a for a in cli.parser()._actions if a.dest == 'phase').choices
        for name, sub in choices.items():
            wanted = len(sub._positionals._group_actions)
            method = getattr(Orchestrator, name.replace('-', '_'))
            self.assertEqual(len(inspect.signature(method).parameters) - 1, wanted, name)


if __name__ == '__main__':
    unittest.main()
