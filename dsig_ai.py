"""Connecteur DSIG AI Gateway (bibliothèque standard uniquement, désactivé par défaut).

Contrat : uniquement les routes publiées par la passerelle et figées dans
``contracts/dsig-ai-gateway-openapi-b8dee3c.json`` (version qualifiée sur OVH) (/v1/chat, /v1/documents/extract,
/v1/rag/documents, /v1/rag/query, /v1/jobs, /v1/jobs/{id}, /v1/models, /readyz).

Règles :
- désactivé sauf ``DSIG_AI_ENABLED=1`` ; refusé en PROD (``DSIG_ENV=PROD``) tant que la
  passerelle n'est pas qualifiée ; données synthétiques uniquement (``DSIG_AI_DATA_MODE``) ;
- clé côté serveur seulement, jamais journalisée ni renvoyée au navigateur ;
- HTTPS obligatoire, sauf boucle locale (tests synthétiques) ;
- délais bornés, nouvelles tentatives bornées et réservées aux appels idempotents ;
- un identifiant de corrélation ``X-Request-ID`` par appel logique, conservé entre tentatives ;
- aucun fournisseur IA tiers, aucun repli : une indisponibilité est signalée telle quelle.
"""
import json
import logging
import os
import re
import socket
import time
import urllib.error
import urllib.request
import uuid
from urllib.parse import quote, urlsplit

LOG = logging.getLogger('dsig.ai')
MAX_RESPONSE = 5 * 1024 * 1024
MAX_PROMPT = 6000
MAX_TOKENS = 256
MAX_QUESTION = 2000
MAX_UPLOAD = 1024 * 1024
COLLECTION = re.compile(r'[a-z0-9][a-z0-9_-]{0,62}')
JOB_TYPES = ('ocr', 'rag_ingest', 'ml_forecast', 'ml_classify', 'ml_anomaly', 'ml_optimize',
             'stt', 'tts', 'vision')
LOOPBACK = ('127.0.0.1', 'localhost', '::1')
MESSAGES = {
    'disabled': "L'assistance IA n'est pas activée sur ce service.",
    'busy': "L'assistant IA est occupé. Réessayez dans quelques instants.",
    'quota': "Le quota d'assistance IA est atteint pour la période en cours.",
    'too_large': 'La demande dépasse la taille acceptée par l’assistant IA.',
    'invalid': 'La demande a été refusée par l’assistant IA (format invalide).',
    'unreadable': 'Le document n’a pas pu être lu par l’assistant IA.',
    'not_found': 'Traitement IA introuvable.',
    'misconfigured': "L'assistance IA est mal configurée. Contactez l'administrateur.",
    'unavailable': "L'assistant IA est indisponible. Le traitement n'a pas été effectué.",
    'invalid_response': "Réponse inattendue de l'assistant IA. Le traitement n'a pas été effectué.",
}


class ConfigError(ValueError):
    """Configuration IA refusée : le service ne doit pas démarrer avec elle."""


class GatewayError(Exception):
    def __init__(self, reason, status=None, code='', request_id=None, retry_after=None):
        super().__init__(reason)
        self.reason, self.status, self.code = reason, status, code
        self.request_id, self.retry_after = request_id, retry_after

    @property
    def user_message(self):
        return MESSAGES.get(self.reason, MESSAGES['unavailable'])


class Config:
    __slots__ = ('base_url', '_key', 'timeout', 'max_retries', 'max_retry_wait', 'features')

    def __init__(self, base_url, key, timeout=60.0, max_retries=2, max_retry_wait=30.0, features=()):
        self.base_url, self._key = base_url, key
        self.timeout, self.max_retries, self.max_retry_wait = timeout, max_retries, max_retry_wait
        self.features = frozenset(features)

    def allows(self, feature):
        """Chaque fonctionnalité IA est activée individuellement (DSIG_AI_FEATURES)."""
        return feature in self.features

    def __repr__(self):
        return f'Config(base_url={self.base_url!r}, key=***, timeout={self.timeout})'

    def authorization(self):
        return 'Bearer ' + self._key


def _number(env, name, default, low, high, kind=float):
    raw = env.get(name, '')
    if raw == '':
        return default
    try:
        value = kind(raw)
    except ValueError:
        raise ConfigError(f'{name} invalide.') from None
    if not low <= value <= high:
        raise ConfigError(f'{name} doit être compris entre {low} et {high}.')
    return value


FEATURES = ('request_triage',)


def load_config(env=None):
    """Retourne None si l'IA est désactivée ; lève ConfigError si l'activation est invalide."""
    env = os.environ if env is None else env
    flag = env.get('DSIG_AI_ENABLED', '')
    if flag not in ('', '0', '1'):
        raise ConfigError('DSIG_AI_ENABLED doit valoir 0 ou 1.')
    if flag != '1':
        return None
    if env.get('DSIG_ENV') == 'PROD':
        raise ConfigError('Assistance IA interdite en PROD avant qualification de la passerelle.')
    if env.get('DSIG_AI_DATA_MODE') != 'SYNTHETIC':
        raise ConfigError('DSIG_AI_DATA_MODE=SYNTHETIC obligatoire avant validation des traitements réels.')
    url = env.get('DSIG_AI_GATEWAY_URL', '').rstrip('/')
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname or parts.query or parts.fragment \
            or parts.username or parts.password:
        raise ConfigError('DSIG_AI_GATEWAY_URL invalide.')
    if parts.scheme == 'http' and parts.hostname not in LOOPBACK:
        raise ConfigError('DSIG_AI_GATEWAY_URL doit utiliser HTTPS (HTTP réservé à la boucle locale).')
    key = env.get('DSIG_AI_GATEWAY_KEY', '')
    if len(key) < 32 or any(c.isspace() for c in key) or not key.isprintable():
        raise ConfigError('DSIG_AI_GATEWAY_KEY absente ou trop courte (32 caractères minimum).')
    features = [f for f in env.get('DSIG_AI_FEATURES', '').split(',') if f]
    if any(f not in FEATURES for f in features) or len(set(features)) != len(features):
        raise ConfigError('DSIG_AI_FEATURES contient une fonctionnalité inconnue ou dupliquée.')
    return Config(url, key, features=features,
                  timeout=_number(env, 'DSIG_AI_TIMEOUT_SECONDS', 60.0, 5, 240),
                  max_retries=_number(env, 'DSIG_AI_MAX_RETRIES', 2, 0, 3, int),
                  max_retry_wait=_number(env, 'DSIG_AI_MAX_RETRY_WAIT_SECONDS', 30.0, 0, 120))


def new_request_id():
    return 'dsig-' + uuid.uuid4().hex


def _retry_after(value):
    try:
        return max(0.0, float(value)) if value is not None else None
    except ValueError:
        return None


def _reason(status, code):
    if status in (401, 403):
        return 'misconfigured'
    if status == 429:
        return 'quota' if code == 'quota_exceeded' else 'busy'
    if status == 413:
        return 'too_large'
    if status == 404:
        return 'not_found'
    if status == 422:
        return 'unreadable' if code in ('unreadable', 'extraction_failed', 'unsupported_media_type') else 'invalid'
    return 'unavailable'


RETRYABLE = ('busy', 'unavailable')


class Client:
    def __init__(self, config, opener=None, sleep=time.sleep):
        self.config = config
        self._open = opener or urllib.request.build_opener(urllib.request.HTTPHandler,
                                                           urllib.request.HTTPSHandler).open
        self._sleep = sleep

    def _once(self, method, path, body, content_type, request_id):
        headers = {'Authorization': self.config.authorization(), 'Accept': 'application/json',
                   'X-Request-ID': request_id, 'User-Agent': 'dsig-consulting-ai/1'}
        if content_type:
            headers['Content-Type'] = content_type
        req = urllib.request.Request(self.config.base_url + path, data=body, headers=headers, method=method)
        try:
            with self._open(req, timeout=self.config.timeout) as resp:
                raw = resp.read(MAX_RESPONSE + 1)
                status = resp.status
        except urllib.error.HTTPError as exc:
            raw, status = exc.read(64 * 1024), exc.code
            try:
                err = json.loads(raw or b'{}').get('error') or {}
            except (ValueError, AttributeError):
                err = {}
            code = err.get('code', '') if isinstance(err, dict) else ''
            rid = (err.get('request_id') if isinstance(err, dict) else None) or exc.headers.get('X-Request-ID') or request_id
            reason = _reason(status, code)
            (LOG.error if reason == 'misconfigured' else LOG.warning)(
                'dsig_ai_error status=%s code=%s request_id=%s', status, code or '-', rid)
            raise GatewayError(reason, status, code, rid, _retry_after(exc.headers.get('Retry-After'))) from None
        except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
            LOG.warning('dsig_ai_unreachable request_id=%s kind=%s', request_id, type(exc).__name__)
            raise GatewayError('unavailable', request_id=request_id) from None
        if len(raw) > MAX_RESPONSE or status not in (200, 201, 202):
            raise GatewayError('invalid_response', status, request_id=request_id)
        try:
            data = json.loads(raw)
        except ValueError:
            raise GatewayError('invalid_response', status, request_id=request_id) from None
        if not isinstance(data, dict):
            raise GatewayError('invalid_response', status, request_id=request_id)
        return data

    def _call(self, method, path, *, idempotent, body=None, content_type=None, request_id=None):
        rid = request_id or new_request_id()
        attempts = 1 + (self.config.max_retries if idempotent else 0)
        for attempt in range(attempts):
            try:
                return self._once(method, path, body, content_type, rid), rid
            except GatewayError as exc:
                if exc.reason not in RETRYABLE or attempt + 1 >= attempts:
                    raise
                wait = exc.retry_after if exc.retry_after is not None else 2 ** attempt
                self._sleep(min(wait, self.config.max_retry_wait))
        raise AssertionError('unreachable')

    @staticmethod
    def _json(payload):
        return json.dumps(payload, ensure_ascii=False).encode('utf-8'), 'application/json'

    # --- Routes du contrat -------------------------------------------------
    def ready(self):
        data, _ = self._call('GET', '/readyz', idempotent=True)
        return data

    def models(self):
        data, _ = self._call('GET', '/v1/models', idempotent=True)
        return data

    def chat(self, prompt, max_tokens=MAX_TOKENS, request_id=None):
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > MAX_PROMPT:
            raise GatewayError('too_large' if isinstance(prompt, str) and len(prompt) > MAX_PROMPT else 'invalid')
        if not isinstance(max_tokens, int) or not 1 <= max_tokens <= MAX_TOKENS:
            raise GatewayError('invalid')
        body, ctype = self._json({'prompt': prompt, 'max_tokens': max_tokens})
        # Une génération n'est pas idempotente : jamais rejouée automatiquement.
        data, rid = self._call('POST', '/v1/chat', idempotent=False, body=body, content_type=ctype,
                               request_id=request_id)
        if not isinstance(data.get('text'), str) or not isinstance(data.get('model'), str):
            raise GatewayError('invalid_response', request_id=rid)
        return {'text': data['text'], 'model': data['model'], 'request_id': data.get('request_id') or rid,
                'usage': data.get('usage') if isinstance(data.get('usage'), dict) else {}}

    @staticmethod
    def _multipart(filename, data, content_type, fields=()):
        boundary = 'dsig-' + uuid.uuid4().hex
        safe = re.sub(r'[^A-Za-z0-9._-]', '_', filename)[:80] or 'document'
        parts = []
        for name, value in fields:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{safe}"\r\n'
                     f'Content-Type: {content_type}\r\n\r\n'.encode() + data + b'\r\n')
        parts.append(f'--{boundary}--\r\n'.encode())
        return b''.join(parts), 'multipart/form-data; boundary=' + boundary

    @staticmethod
    def _check_file(data, content_type):
        if not isinstance(data, bytes) or not data:
            raise GatewayError('invalid')
        if len(data) > MAX_UPLOAD:
            raise GatewayError('too_large')
        if content_type not in ('application/pdf', 'image/png', 'image/jpeg', 'text/plain'):
            raise GatewayError('invalid')

    def extract(self, filename, data, content_type='application/pdf', request_id=None):
        self._check_file(data, content_type)
        body, ctype = self._multipart(filename, data, content_type)
        # Chaque extraction consomme une inférence et du quota : jamais rejouée (aligné sur le SDK).
        result, rid = self._call('POST', '/v1/documents/extract', idempotent=False, body=body,
                                 content_type=ctype, request_id=request_id)
        if not isinstance(result.get('pages'), list) or not isinstance(result.get('mime_type'), str):
            raise GatewayError('invalid_response', request_id=rid)
        return result

    def rag_ingest(self, collection, filename, data, content_type='application/pdf', request_id=None):
        if not isinstance(collection, str) or not COLLECTION.fullmatch(collection):
            raise GatewayError('invalid')
        self._check_file(data, content_type)
        body, ctype = self._multipart(filename, data, content_type, (('collection', collection),))
        # Idempotent côté passerelle (déduplication par empreinte du contenu).
        result, rid = self._call('POST', '/v1/rag/documents', idempotent=True, body=body,
                                 content_type=ctype, request_id=request_id)
        if not isinstance(result.get('document_id'), str):
            raise GatewayError('invalid_response', request_id=rid)
        return result

    def rag_query(self, collection, question, top_k=4, request_id=None):
        if not isinstance(collection, str) or not COLLECTION.fullmatch(collection):
            raise GatewayError('invalid')
        if not isinstance(question, str) or not question.strip() or len(question) > MAX_QUESTION:
            raise GatewayError('invalid')
        if not isinstance(top_k, int) or not 1 <= top_k <= 10:
            raise GatewayError('invalid')
        body, ctype = self._json({'collection': collection, 'question': question, 'top_k': top_k})
        # Une requête RAG génère une réponse : jamais rejouée automatiquement (aligné sur le SDK).
        result, rid = self._call('POST', '/v1/rag/query', idempotent=False, body=body, content_type=ctype,
                                 request_id=request_id)
        citations = result.get('citations')
        if not isinstance(result.get('answer'), str) or not isinstance(citations, list):
            raise GatewayError('invalid_response', request_id=rid)
        # Une réponse sans source n'est jamais présentée comme exploitable.
        usable = bool(citations) and not result.get('insufficient_information')
        return {'answer': result['answer'], 'citations': citations, 'usable': usable,
                'request_id': result.get('request_id') or rid}

    def submit_job(self, job_type, payload, idempotency_key, priority=5, request_id=None):
        if job_type not in JOB_TYPES or not isinstance(payload, dict):
            raise GatewayError('invalid')
        if not isinstance(idempotency_key, str) or not re.fullmatch(r'[A-Za-z0-9._:-]{8,128}', idempotency_key):
            raise GatewayError('invalid')
        body, ctype = self._json({'type': job_type, 'payload': payload, 'priority': priority,
                                  'idempotency_key': idempotency_key})
        # La clé d'idempotence rend la soumission rejouable sans doublon.
        result, rid = self._call('POST', '/v1/jobs', idempotent=True, body=body, content_type=ctype,
                                 request_id=request_id)
        if not isinstance(result.get('id'), str) or not isinstance(result.get('status'), str):
            raise GatewayError('invalid_response', request_id=rid)
        return result

    def job(self, job_id):
        if not isinstance(job_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', job_id):
            raise GatewayError('invalid')
        result, rid = self._call('GET', '/v1/jobs/' + quote(job_id, safe=''), idempotent=True)
        if not isinstance(result.get('status'), str):
            raise GatewayError('invalid_response', request_id=rid)
        return result


def from_env(env):
    config = load_config(env)
    return Client(config) if config else None
