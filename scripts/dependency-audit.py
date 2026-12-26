"""Audit the requirement files with pip-audit and write the evidence that ran."""
import hashlib
import json
import platform
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COVERAGE = {'3.10': ('requirements.txt', 'requirements-dev.txt'),
            '3.12': ('requirements.txt', 'requirements-dev.txt', 'scripts/requirements-public-media.txt')}
# Reviewed exceptions: one advisory, one package at one exact version, with a short end date.
EXCEPTIONS = ROOT / 'deploy' / 'dependency-audit-exceptions.json'
MAX_DAYS = 90


def run(*args):
    return subprocess.run([sys.executable, '-m', 'pip_audit', *args], cwd=ROOT, stdout=subprocess.PIPE,
                          text=True, timeout=600)


def tracked():
    names = subprocess.run(['git', '-C', str(ROOT), 'ls-files'], stdout=subprocess.PIPE, text=True,
                           check=True).stdout.splitlines()
    return {n for n in names if re.fullmatch(r'(.*/)?requirements[^/]*\.txt', n)}


def exceptions(today, path=EXCEPTIONS):
    """Active exceptions as {(package, version): {advisory ids}}; an expired one no longer applies."""
    document = json.loads(path.read_text(encoding='utf-8'))
    if set(document) != {'schema_version', 'exceptions'} or document['schema_version'] != 1:
        raise ValueError('exception file schema')
    active = {}
    for item in document['exceptions']:
        if set(item) != {'id', 'package', 'version', 'expires', 'reason'}:
            raise ValueError('exception fields')
        if not re.fullmatch(r'(GHSA(-[23456789cfghjmpqrvwx]{4}){3}|PYSEC-\d{4}-\d+|CVE-\d{4}-\d+)', item['id']):
            raise ValueError('exception advisory id')
        if not re.fullmatch(r'[a-z0-9][a-z0-9._-]*', item['package']) or not re.fullmatch(r'\d+(\.\d+)+', item['version']):
            raise ValueError('exception package or version')
        if len(item['reason'].strip()) < 40:
            raise ValueError('exception reason')
        expires = date.fromisoformat(item['expires'])
        if (expires - today).days > MAX_DAYS:
            raise ValueError('exception lasts too long')
        if expires >= today:
            active.setdefault((item['package'], item['version']), set()).add(item['id'])
    return active


def audit(commit, invoke=run, files=tracked, python=platform.python_version(), today=None, allowed=None):
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('exact commit required')
    paths = COVERAGE['.'.join(python.split('.')[:2])]
    if files() != {p for covered in COVERAGE.values() for p in covered}:
        raise ValueError('requirement file audited by no interpreter, or absent')
    if allowed is None:
        allowed = exceptions(today or datetime.now(timezone.utc).date())
    version = re.search(r'\d+(\.\d+)+', invoke('--version').stdout).group()
    found, clean = {}, True
    for path in paths:
        result = invoke('--strict', '--progress-spinner', 'off', '--format', 'json', '-r', path)
        rows = json.loads(result.stdout)['dependencies']
        kept = 0
        for row in rows:
            if 'skip_reason' in row:
                continue  # not audited: the exit code already fails the run
            excused = allowed.get((row['name'].lower(), row.get('version')), set())
            ids = {v['id'] for v in row['vulns']} - excused
            kept += len(ids)
            for advisory in sorted({v['id'] for v in row['vulns']} & excused):
                print('exception applied: %s %s %s' % (row['name'], row['version'], advisory), file=sys.stderr)
            found.setdefault((row['name'], row['version']), set()).update(ids)
        # pip-audit exits 1 when it finds a vulnerability; that exit is forgiven only when every finding is excused
        # and no dependency was skipped (--strict also exits 1 for an unaudited dependency).
        forgiven = result.returncode == 1 and not kept and all('skip_reason' not in r for r in rows) and any(
            r['vulns'] for r in rows)
        clean = clean and (result.returncode == 0 or forgiven)
    dependencies = [dict(name=n, version=v, vulns=sorted(ids)) for (n, v), ids in sorted(found.items())]
    count = sum(len(d['vulns']) for d in dependencies)
    return dict(schema_version=1, scope='rec_dependency_audit', git_commit=commit, tool='pip-audit',
                tool_version=version, python=python, platform=platform.platform(),
                created_at=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                requirements={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths},
                dependencies=dependencies, vulnerabilities=count,
                status='PASS' if dependencies and clean and not count else 'FAIL', production_authorized=False)


if __name__ == '__main__':
    commit, output = sys.argv[1:]
    report = audit(commit)
    with open(output, 'x', encoding='utf-8') as out:
        json.dump(report, out, sort_keys=True, indent=2)
    print(json.dumps(report, sort_keys=True))
    raise SystemExit(0 if report['status'] == 'PASS' else 1)
