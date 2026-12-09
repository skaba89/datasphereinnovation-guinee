"""Tests du connecteur DSIG AI Gateway.

Tous ces tests sont SIMULÉS : ils utilisent une passerelle factice locale
(ThreadingHTTPServer sur 127.0.0.1) qui vérifie chaque requête contre le contrat
OpenAPI figé dans contracts/dsig-ai-gateway-openapi-b8dee3c.json (version qualifiée sur OVH). Ils ne prouvent pas le
fonctionnement de la véritable passerelle (voir docs/AI_GATEWAY_INTEGRATION.md).
"""
import json
import logging
import re
import threading
import unittest
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import dsig_ai

KEY = 'k' * 40
CONTRACT = json.loads(Path(__file__).with_name('contracts').joinpath('dsig-ai-gateway-openapi-b8dee3c.json')
                      .read_text(encoding='utf-8'))
PATHS = CONTRACT['paths']
SCHEMAS = CONTRACT['components']['schemas']


def contract_route(method, path):
    for template, ops in PATHS.items():
        if re.fullmatch(re.sub(r'\{[^}]+\}', '[^/]+', template), path) and method.lower() in ops:
            return template
    return None


def check_json_body(schema_name, body):
    """Validation minimale mais stricte : champs connus, requis, bornes du contrat."""
    schema = SCHEMAS[schema_name]
    props = schema['properties']
    assert set(body) <= set(props), f'champs hors contrat: {set(body) - set(props)}'
    assert set(schema.get('required', [])) <= set(body), 'champ requis absent'
    for name, value in body.items():
        spec = props[name]
        if 'maxLength' in spec:
            assert len(value) <= spec['maxLength'], name
        if 'maximum' in spec:
            assert value <= spec['maximum'], name
        if 'minimum' in spec:
            assert value >= spec['minimum'], name
        if 'pattern' in spec:
            assert re.search(spec['pattern'], value), name


class FakeGateway:
    """Passerelle factice : file de réponses scriptées + journal des requêtes reçues."""

    def __init__(self):
        self.responses, self.requests, self.violations = [], [], []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _serve(self):
                length = int(self.headers.get('Content-Length') or 0)
                raw = self.rfile.read(length)
                path = self.path.split('?')[0]
                record = {'method': self.command, 'path': path, 'headers': {k.lower(): v for k, v in self.headers.items()}, 'raw': raw}
                try:
                    template = contract_route(self.command, path)
                    assert template, f'route hors contrat: {self.command} {path}'
                    record['route'] = template
                    if template != '/readyz':
                        assert self.headers.get('Authorization') == 'Bearer ' + KEY, 'authentification'
                    assert re.fullmatch(r'dsig-[0-9a-f]{32}', self.headers.get('X-Request-ID', '')), 'X-Request-ID'
                    ctype = self.headers.get('Content-Type', '')
                    if ctype == 'application/json':
                        record['json'] = json.loads(raw)
                        name = {'/v1/chat': 'ChatRequest', '/v1/rag/query': 'RagQuery', '/v1/jobs': 'JobCreate'}[template]
                        check_json_body(name, record['json'])
                    elif ctype.startswith('multipart/form-data'):
                        msg = BytesParser(policy=HTTP).parsebytes(b'Content-Type: ' + ctype.encode() + b'\r\n\r\n' + raw)
                        fields = {p.get_param('name', header='content-disposition'): p for p in msg.iter_parts()}
                        body = {'/v1/documents/extract': 'Body_extract_document_v1_documents_extract_post',
                                '/v1/rag/documents': 'Body_ingest_document_v1_rag_documents_post'}[template]
                        allowed = SCHEMAS[body]['properties']
                        assert set(fields) <= set(allowed) and 'file' in fields, 'multipart hors contrat'
                        record['fields'] = {k: v.get_payload(decode=True) for k, v in fields.items()}
                        record['filename'] = fields['file'].get_filename()
                except AssertionError as exc:
                    fake.violations.append(str(exc))
                fake.requests.append(record)
                status, body, headers = fake.responses.pop(0) if fake.responses else (500, {}, {})
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = _serve

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def env(**over):
    base = {'DSIG_ENV': 'REC', 'DSIG_AI_ENABLED': '1', 'DSIG_AI_DATA_MODE': 'SYNTHETIC',
            'DSIG_AI_GATEWAY_URL': 'https://ia.example.test', 'DSIG_AI_GATEWAY_KEY': KEY}
    base.update(over)
    return {k: v for k, v in base.items() if v is not None}


class ConfigTests(unittest.TestCase):
    def test_disabled_by_default(self):
        self.assertIsNone(dsig_ai.load_config({}))
        self.assertIsNone(dsig_ai.from_env({'DSIG_AI_ENABLED': '0', 'DSIG_AI_GATEWAY_KEY': KEY}))

    def test_valid_activation(self):
        config = dsig_ai.load_config(env(DSIG_AI_GATEWAY_URL='https://ia.example.test/', DSIG_AI_TIMEOUT_SECONDS='30'))
        self.assertEqual(config.base_url, 'https://ia.example.test')
        self.assertEqual(config.timeout, 30.0)
        self.assertNotIn(KEY, repr(config))

    def test_refused_activations(self):
        cases = [
            env(DSIG_AI_ENABLED='oui'),
            env(DSIG_ENV='PROD'),
            env(DSIG_AI_DATA_MODE=None),
            env(DSIG_AI_DATA_MODE='REAL'),
            env(DSIG_AI_GATEWAY_URL=None),
            env(DSIG_AI_GATEWAY_URL='ftp://ia.example.test'),
            env(DSIG_AI_GATEWAY_URL='http://ia.example.test'),
            env(DSIG_AI_GATEWAY_URL='https://user:pw@ia.example.test'),
            env(DSIG_AI_GATEWAY_URL='https://ia.example.test/?x=1'),
            env(DSIG_AI_GATEWAY_KEY=None),
            env(DSIG_AI_GATEWAY_KEY='court'),
            env(DSIG_AI_GATEWAY_KEY='k' * 39 + ' '),
            env(DSIG_AI_TIMEOUT_SECONDS='1'),
            env(DSIG_AI_TIMEOUT_SECONDS='abc'),
            env(DSIG_AI_MAX_RETRIES='9'),
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(dsig_ai.ConfigError):
                dsig_ai.load_config(case)

    def test_http_allowed_on_loopback_only(self):
        self.assertIsNotNone(dsig_ai.load_config(env(DSIG_AI_GATEWAY_URL='http://127.0.0.1:9000')))


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.gw = FakeGateway()
        self.addCleanup(self.gw.close)
        self.sleeps = []
        config = dsig_ai.load_config(env(DSIG_AI_GATEWAY_URL=self.gw.url, DSIG_AI_TIMEOUT_SECONDS='5'))
        self.client = dsig_ai.Client(config, sleep=self.sleeps.append)

    def tearDown(self):
        self.assertEqual(self.gw.violations, [])

    def reply(self, status, body, **headers):
        self.gw.responses.append((status, body, headers))

    def test_every_route_used_exists_in_contract(self):
        used = {('GET', '/readyz'), ('GET', '/v1/models'), ('POST', '/v1/chat'), ('POST', '/v1/documents/extract'),
                ('POST', '/v1/rag/documents'), ('POST', '/v1/rag/query'), ('POST', '/v1/jobs'),
                ('GET', '/v1/jobs/{job_id}')}
        for method, path in used:
            self.assertIn(method.lower(), PATHS[path])

    def test_chat_contract_and_correlation(self):
        self.reply(200, {'model': 'qwen3:0.6b', 'text': 'Réponse synthétique', 'request_id': 'gw-1',
                         'usage': {'prompt_tokens': 3, 'completion_tokens': 2, 'duration_ms': 10}})
        out = self.client.chat('Question synthétique', max_tokens=64, request_id='dsig-' + 'a' * 32)
        self.assertEqual(out['text'], 'Réponse synthétique')
        self.assertEqual(out['request_id'], 'gw-1')
        sent = self.gw.requests[0]
        self.assertEqual(sent['json'], {'prompt': 'Question synthétique', 'max_tokens': 64})
        self.assertEqual(sent['headers']['x-request-id'], 'dsig-' + 'a' * 32)

    def test_chat_is_never_retried(self):
        self.reply(503, {'error': {'code': 'unavailable', 'message': 'x', 'request_id': 'gw-2'}})
        with self.assertRaises(dsig_ai.GatewayError) as ctx:
            self.client.chat('Question')
        self.assertEqual(ctx.exception.reason, 'unavailable')
        self.assertEqual(ctx.exception.request_id, 'gw-2')
        self.assertEqual(len(self.gw.requests), 1)
        self.assertEqual(self.sleeps, [])

    def test_chat_local_bounds_without_network(self):
        for prompt, tokens, reason in (('x' * 6001, 10, 'too_large'), ('  ', 10, 'invalid'), ('ok', 257, 'invalid'),
                                       ('ok', 0, 'invalid')):
            with self.subTest(reason=reason), self.assertRaises(dsig_ai.GatewayError) as ctx:
                self.client.chat(prompt, max_tokens=tokens)
            self.assertEqual(ctx.exception.reason, reason)
        self.assertEqual(self.gw.requests, [])

    def test_error_mapping(self):
        cases = [(401, 'unauthorized', 'misconfigured'), (403, 'forbidden', 'misconfigured'),
                 (429, 'quota_exceeded', 'quota'), (413, 'too_large', 'too_large'),
                 (422, 'validation_error', 'invalid'), (422, 'extraction_failed', 'unreadable'),
                 (500, 'internal', 'unavailable')]
        for status, code, reason in cases:
            with self.subTest(status=status, code=code):
                self.reply(status, {'error': {'code': code, 'message': 'm', 'request_id': 'r'}})
                with self.assertRaises(dsig_ai.GatewayError) as ctx:
                    self.client.chat('Question')
                self.assertEqual(ctx.exception.reason, reason)
                self.assertTrue(ctx.exception.user_message)

    def test_idempotent_call_retries_bounded_with_same_request_id(self):
        for _ in range(3):
            self.reply(429, {'error': {'code': 'busy', 'message': 'occupé'}}, **{'Retry-After': '1'})
        with self.assertRaises(dsig_ai.GatewayError) as ctx:
            self.client.models()
        self.assertEqual(ctx.exception.reason, 'busy')
        self.assertEqual(len(self.gw.requests), 3)  # 1 + DSIG_AI_MAX_RETRIES (2)
        self.assertEqual(self.sleeps, [1.0, 1.0])
        self.assertEqual(len({r['headers']['x-request-id'] for r in self.gw.requests}), 1)

    def test_retry_then_success_and_wait_is_capped(self):
        self.reply(503, {'error': {'code': 'unavailable', 'message': 'x'}}, **{'Retry-After': '999'})
        self.reply(200, {'object': 'list', 'data': []})
        self.assertEqual(self.client.models(), {'object': 'list', 'data': []})
        self.assertEqual(self.sleeps, [30.0])

    def test_quota_is_not_retried(self):
        self.reply(429, {'error': {'code': 'quota_exceeded', 'message': 'q'}}, **{'Retry-After': '60'})
        with self.assertRaises(dsig_ai.GatewayError) as ctx:
            self.client.models()
        self.assertEqual((ctx.exception.reason, ctx.exception.retry_after), ('quota', 60.0))
        self.assertEqual(len(self.gw.requests), 1)

    def test_invalid_responses(self):
        for body in (b'pas du json', b'[1,2]', {'model': 'm'}):
            with self.subTest(body=body):
                self.reply(200, body)
                with self.assertRaises(dsig_ai.GatewayError) as ctx:
                    self.client.chat('Question')
                self.assertEqual(ctx.exception.reason, 'invalid_response')

    def test_extract_multipart_contract(self):
        self.reply(200, {'mime_type': 'application/pdf', 'pages': [{'number': 1, 'text': 'Facture', 'method': 'pdf_text',
                                                                    'confidence': None}], 'warnings': []})
        out = self.client.extract('../../Devis client "X".pdf', b'%PDF-1.4 synthetique')
        self.assertEqual(out['pages'][0]['text'], 'Facture')
        sent = self.gw.requests[0]
        self.assertEqual(sent['fields']['file'], b'%PDF-1.4 synthetique')
        self.assertNotIn('/', sent['filename'])
        self.assertNotIn('"', sent['filename'])

    def test_extract_local_limits(self):
        with self.assertRaises(dsig_ai.GatewayError) as ctx:
            self.client.extract('a.pdf', b'x' * (dsig_ai.MAX_UPLOAD + 1))
        self.assertEqual(ctx.exception.reason, 'too_large')
        with self.assertRaises(dsig_ai.GatewayError):
            self.client.extract('a.exe', b'MZ', content_type='application/x-msdownload')
        self.assertEqual(self.gw.requests, [])

    def test_rag_ingest_and_query_with_citations(self):
        self.reply(200, {'document_id': 'd1', 'chunks': 2, 'created': True})
        self.reply(200, {'answer': 'Date limite : 15/12.', 'insufficient_information': False, 'request_id': 'gw-3',
                         'citations': [{'document_id': 'd1', 'chunk_id': 'c1', 'score': 0.8, 'excerpt': 'limite 15/12'}]})
        self.assertEqual(self.client.rag_ingest('dao-test', 'dao.txt', b'texte', 'text/plain')['document_id'], 'd1')
        self.assertEqual(self.gw.requests[0]['fields']['collection'], b'dao-test')
        out = self.client.rag_query('dao-test', 'Quelle est la date limite ?')
        self.assertTrue(out['usable'])
        self.assertEqual(out['citations'][0]['excerpt'], 'limite 15/12')

    def test_rag_answer_without_sources_is_not_usable(self):
        self.reply(200, {'answer': 'Peut-être', 'insufficient_information': False, 'citations': []})
        self.reply(200, {'answer': '', 'insufficient_information': True, 'citations': [
            {'document_id': 'd', 'chunk_id': 'c', 'score': 0.1, 'excerpt': 'e'}]})
        self.assertFalse(self.client.rag_query('dao-test', 'Question ?')['usable'])
        self.assertFalse(self.client.rag_query('dao-test', 'Question ?')['usable'])

    def test_rag_collection_validated_locally(self):
        for bad in ('Majuscules', '-x', 'a' * 64, 'a/b'):
            with self.subTest(bad=bad), self.assertRaises(dsig_ai.GatewayError):
                self.client.rag_query(bad, 'Question ?')
        self.assertEqual(self.gw.requests, [])

    def test_job_submission_is_idempotent_and_polled(self):
        self.reply(503, {'error': {'code': 'unavailable', 'message': 'x'}})
        self.reply(202, {'id': 'job1', 'status': 'queued'})
        self.reply(200, {'id': 'job1', 'status': 'succeeded', 'result': {'label': 'x'}})
        job = self.client.submit_job('ml_classify', {'text': 'synthétique'}, 'dsig-demande-0001')
        self.assertEqual(job['id'], 'job1')
        sent = [r['json'] for r in self.gw.requests[:2]]
        self.assertEqual(sent[0], sent[1])
        self.assertEqual(sent[0]['idempotency_key'], 'dsig-demande-0001')
        self.assertEqual(self.client.job('job1')['status'], 'succeeded')
        with self.assertRaises(dsig_ai.GatewayError):
            self.client.job('../admin')
        with self.assertRaises(dsig_ai.GatewayError):
            self.client.submit_job('ml_classify', {}, 'court')

    def test_unreachable_gateway(self):
        self.gw.close()
        self.addCleanup(lambda: None)
        with self.assertRaises(dsig_ai.GatewayError) as ctx:
            self.client.ready()
        self.assertEqual(ctx.exception.reason, 'unavailable')
        self.assertEqual(len(self.sleeps), 2)

    def test_key_never_logged(self):
        self.reply(401, {'error': {'code': 'unauthorized', 'message': 'clé refusée'}})
        with self.assertLogs('dsig.ai', level=logging.DEBUG) as logs, self.assertRaises(dsig_ai.GatewayError):
            self.client.chat('Question')
        self.assertTrue(logs.output)
        self.assertFalse(any(KEY in line for line in logs.output))


class IsolationTests(unittest.TestCase):
    def test_no_third_party_ai_provider_in_connector(self):
        source = Path(dsig_ai.__file__).read_text(encoding='utf-8').lower()
        for name in ('openai', 'anthropic', 'gemini', 'groq', 'mistral', 'openrouter'):
            self.assertNotIn(name, source)

    def test_key_absent_from_frontend_assets(self):
        dist = Path(__file__).with_name('dist')
        for path in dist.rglob('*'):
            if path.is_file() and path.suffix in ('.js', '.html', '.json'):
                text = path.read_text(encoding='utf-8', errors='ignore')
                self.assertNotIn('DSIG_AI_GATEWAY_KEY', text, path)


if __name__ == '__main__':
    unittest.main()
