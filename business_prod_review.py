"""Offline Business Suite production architecture review, never an activation path."""
import ast
import hashlib
import hmac
import json
from pathlib import Path
import re
import sys

import prod_compose
import prod_config

MAX_INPUT = 1024 * 1024
MAX_SOURCE = 1024 * 1024

PARSER = ast.parse("parser = argparse.ArgumentParser(description=__doc__)").body[0]
PARSED = ast.parse("args = parser.parse_args()").body[0]
MODE = ast.parse("mode = os.environ.get('DSIG_ENV', 'REC')").body[0]
LOCK = ast.parse(
    "if mode not in ('DEV', 'REC'):\n"
    "    raise SystemExit('Production bloquée : validation de sécurité requise.')\n"
).body[0]


def same_ast(a, b):
    return ast.dump(a) == ast.dump(b)


def parser_argument(node):
    """Only side-effect-free declarative CLI registration is allowed before the lock."""
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        return False
    call = node.value
    if not same_ast(call.func, ast.parse('parser.add_argument', mode='eval').body):
        return False
    if any(kw.arg is None for kw in call.keywords):
        return False
    allowed = (ast.Constant, ast.Tuple, ast.List, ast.Load, ast.Name)
    for value in [*call.args, *(kw.value for kw in call.keywords)]:
        for part in ast.walk(value):
            if not isinstance(part, allowed) or isinstance(part, ast.Name) and part.id != 'int':
                return False
    return True


def early_lock(source):
    """Check the precise AST prefix of current main(); deliberately fail on unreviewed changes."""
    if not isinstance(source, bytes) or not 0 < len(source) <= MAX_SOURCE:
        return False
    try:
        tree = ast.parse(source)
        mains = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                 and n.name == 'main']
        if len(mains) != 1:
            return False
        main = mains[0]
        if (not isinstance(main, ast.FunctionDef) or main.decorator_list
                or main.args.args or main.args.posonlyargs or main.args.kwonlyargs
                or main.args.vararg or main.args.kwarg):
            return False
        body = main.body
        if not body or not same_ast(body[0], PARSER):
            return False
        index = 1
        while index < len(body) and parser_argument(body[index]):
            index += 1
        return index > 1 and len(body) >= index + 3 and all(
            same_ast(node, expected)
            for node, expected in zip(body[index:index+3], (PARSED, MODE, LOCK))
        )
    except (SyntaxError, ValueError, RecursionError, UnicodeError):
        return False


def unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate key')
        out[key] = value
    return out


def evaluate(request, source):
    checks = dict.fromkeys(('input', 'source_identity', 'early_lock_shape',
                            'review_topology', 'configuration_separation'), 'NOT_RUN')
    try:
        checks['input'] = 'FAIL'
        required = {'expected_server_sha256', 'expected_image', 'expected_port',
                    'compose', 'rec', 'candidate'}
        if not isinstance(request, dict) or set(request) != required:
            raise ValueError('invalid fields')
        checksum = request['expected_server_sha256']
        if (not isinstance(checksum, str) or not re.fullmatch(r'[0-9a-f]{64}', checksum)
                or type(request['expected_port']) is not int):
            raise ValueError('invalid reference')
        checks['input'] = 'PASS'
        checks['source_identity'] = 'FAIL'
        if (not isinstance(source, bytes) or not 0 < len(source) <= MAX_SOURCE
                or not hmac.compare_digest(hashlib.sha256(source).hexdigest(), checksum)):
            raise ValueError('wrong source')
        checks['source_identity'] = 'PASS'
        checks['early_lock_shape'] = 'PASS' if early_lock(source) else 'FAIL'
        if checks['early_lock_shape'] != 'PASS':
            raise ValueError('unexpected startup prefix')
        compose = request['compose']
        checks['review_topology'] = prod_compose.validate(
            compose, request['expected_image'], request['expected_port'])['status']
        if checks['review_topology'] != 'PASS':
            raise ValueError('topology refused')
        checks['configuration_separation'] = prod_config.inspect(
            compose['services']['app']['environment'], request['rec'], request['candidate'])['status']
    except (KeyError, ValueError, TypeError, OSError, AttributeError, RecursionError):
        pass
    return {'status': 'PASS' if all(x == 'PASS' for x in checks.values()) else 'FAIL',
            'scope': 'offline_architecture_review_only', 'checks': checks,
            'production_startup_exercised': False, 'production_authorized': False,
            'deployment_executed': False}


def main():
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT + 1)
        if not 0 < len(raw) <= MAX_INPUT:
            raise ValueError('size')
        request = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
        with (Path(__file__).resolve().parent / 'server.py').open('rb') as stream:
            source = stream.read(MAX_SOURCE + 1)
    except (OSError, ValueError, RecursionError):
        request, source = None, b''
    report = evaluate(request, source)
    print(json.dumps(report, sort_keys=True))
    return int(report['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
