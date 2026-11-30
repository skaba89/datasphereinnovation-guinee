#!/usr/bin/env python3
"""Independent REC restore qualification (operator tool, see docs/REC_RESTORE_QUALIFICATION.md).

  download  fetch one archive from B2 into a new private directory, with a measured receipt
  run       restore, compare, open documents, start two releases; write the JSON evidence

Keys come from the environment (DSIG_BACKUP_KEY, DSIG_DOCUMENT_KEY, DSIG_DOCUMENT_PREVIOUS_KEY,
DSIG_MFA_KEY), never from the command line. Nothing is uploaded, deployed or authorised.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import operations  # noqa: E402
import rec_restore_qualification as core  # noqa: E402
from rec_transaction_journal import canonical  # noqa: E402
from scripts import pra_restore, rec_b2  # noqa: E402

KEYS = ('DSIG_BACKUP_KEY', 'DSIG_DOCUMENT_KEY', 'DSIG_DOCUMENT_PREVIOUS_KEY', 'DSIG_MFA_KEY')


def exporter():
    spec = importlib.util.spec_from_file_location('export_rec_b2', ROOT / 'scripts' / 'export-rec-b2.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def download(name, directory, *, b2=None, run=None):
    adapter = exporter()
    rec_b2.archive_time(name)
    directory = Path(directory)
    directory.mkdir(mode=0o700)
    target = directory / name
    started_at, begin = datetime.now(timezone.utc), time.monotonic()
    try:
        adapter.remote_digest(run or adapter.run_b2, b2 or adapter.B2, rec_b2.object_name(name), directory, name)
        duration = time.monotonic() - begin
        target.chmod(0o600)
        rec_b2.check_archive(target)
        receipt = core.make_receipt(name, target, started_at, duration)
        operations.write_new(directory / 'download.json', canonical(receipt))
    except BaseException:
        target.unlink(missing_ok=True)
        (directory / 'download.json').unlink(missing_ok=True)
        directory.rmdir()
        raise
    return receipt


def release_identity(root):
    """Digest of every Python module of a source release."""
    files = sorted(p for p in Path(root).glob('*.py') if p.is_file())
    if not any(p.name == 'server.py' for p in files):
        raise ValueError('not an application release')
    h = hashlib.sha256()
    for path in files:
        h.update(path.name.encode() + b'\0' + hashlib.sha256(path.read_bytes()).digest())
    return 'tree:' + h.hexdigest()


def releases(app_roots, images, temporary):
    found = []
    for root in app_roots:
        root = Path(root).resolve(strict=True)
        found.append((release_identity(root),
                      lambda key, data, root=root: pra_restore.run_native(root, key, data, temporary)))
    for image in images:
        found.append((image, lambda key, data, image=image: pra_restore.run_image(image, key, data)))
    return found


def read_json(path):
    raw = Path(path).read_bytes()
    if len(raw) > 65536:
        raise ValueError('receipt too large')
    return json.loads(raw)


def stop(number, _frame):
    raise SystemExit(128 + number)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='action', required=True)
    fetch = sub.add_parser('download')
    fetch.add_argument('--archive', required=True, help='archive file name')
    fetch.add_argument('--directory', required=True, type=Path, help='new private directory')
    run = sub.add_parser('run')
    run.add_argument('--remote', required=True, type=Path)
    run.add_argument('--receipt', required=True, type=Path)
    run.add_argument('--local', required=True, type=Path)
    run.add_argument('--snapshot', required=True, type=Path, help='encrypted snapshot (server.py --backup-encrypted)')
    run.add_argument('--app-root', action='append', default=[], help='source tree of a release, oldest first')
    run.add_argument('--image', action='append', default=[], help='sha256:<image ID> of a release, oldest first')
    run.add_argument('--work-dir', type=Path, default=Path('/dev/shm'), help='memory-backed by default')
    run.add_argument('--max-rpo-seconds', type=int)
    run.add_argument('--max-rto-seconds', type=int)
    run.add_argument('--output', required=True, type=Path, help='new evidence file')
    args = parser.parse_args(argv)
    os.umask(0o077)
    # Turn termination into an exception, so that every temporary directory is removed.
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, stop)
    try:
        if args.action == 'download':
            print(json.dumps(download(args.archive, args.directory), sort_keys=True))
            return 0
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('output exists')
        report = core.qualify(args.remote, args.local, args.snapshot, receipt=read_json(args.receipt),
                              keys={k: os.environ[k] for k in KEYS if os.environ.get(k)},
                              releases=releases(args.app_root, args.image, args.work_dir),
                              temporary_root=args.work_dir, max_rpo=args.max_rpo_seconds,
                              max_rto=args.max_rto_seconds)
        operations.write_new(args.output, canonical(report))
    except (OSError, ValueError, TypeError, rec_b2.Failure) as error:
        print(json.dumps(dict(status='BLOCKED', scope=core.SCOPE, error=type(error).__name__,
                              production_authorized=False)))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
