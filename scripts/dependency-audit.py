"""Audit the requirement files with pip-audit and write the evidence that ran."""
import hashlib
import json
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COVERAGE = {'3.10': ('requirements.txt', 'requirements-dev.txt'),
            '3.12': ('requirements.txt', 'requirements-dev.txt', 'scripts/requirements-public-media.txt')}


def run(*args):
    return subprocess.run([sys.executable, '-m', 'pip_audit', *args], cwd=ROOT, stdout=subprocess.PIPE,
                          text=True, timeout=600)


def tracked():
    names = subprocess.run(['git', '-C', str(ROOT), 'ls-files'], stdout=subprocess.PIPE, text=True,
                           check=True).stdout.splitlines()
    return {n for n in names if re.fullmatch(r'(.*/)?requirements[^/]*\.txt', n)}


def audit(commit, invoke=run, files=tracked, python=platform.python_version()):
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('exact commit required')
    paths = COVERAGE['.'.join(python.split('.')[:2])]
    if files() != {p for covered in COVERAGE.values() for p in covered}:
        raise ValueError('requirement file audited by no interpreter, or absent')
    version = re.search(r'\d+(\.\d+)+', invoke('--version').stdout).group()
    found, clean = {}, True
    for path in paths:
        result = invoke('--strict', '--progress-spinner', 'off', '--format', 'json', '-r', path)
        clean = clean and result.returncode == 0
        for row in json.loads(result.stdout)['dependencies']:
            found.setdefault((row['name'], row['version']), set()).update(v['id'] for v in row['vulns'])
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
