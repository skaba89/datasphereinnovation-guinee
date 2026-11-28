"""Capture and verify a new encrypted archive in the pinned REC container.

Caller must hold the global deployment lock. This adapter is not installed
or exposed by a CLI. Docker is trusted; the result is not a signed attestation.
Only the invocation's private temporary directory may be cleaned.
"""
import hashlib
import json
import re

from rec_backup_journal_gate import generation
from rec_live_preflight import DOCKER,command
from operations import MAX_ENCRYPTED_BYTES


def capture(manifest,*,invoke=command):
    before=generation(manifest,invoke)
    cid=before[0]
    def execute(*args):
        return invoke([DOCKER,'exec',cid,*args])
    def stable():
        if generation(manifest,invoke)!=before:
            raise ValueError('source generation changed')
    execute('python','-c','import os; assert os.environ.get("DSIG_ENV") == "REC"')
    stable()
    directory=execute('mktemp','-d','/tmp/dsig-backup.XXXXXXXX').decode().strip()
    if not re.fullmatch(r'/tmp/dsig-backup\.[A-Za-z0-9]{8}',directory):
        raise ValueError('unexpected temporary directory')
    archive=directory+'/archive.dsigbak'
    try:
        stable()
        execute('python','server.py','--backup-encrypted',archive)
        stable()
        first=execute('sha256sum',archive).decode().split()
        report=json.loads(execute('python','server.py','--verify-encrypted-backup',archive))
        if (report.get('status')!='PASS' or report.get('scope')!='isolated_backup_verification'
                or report.get('temporary_directory_cleaned') is not True
                or report.get('plaintext_output_published') is not False
                or any(report.get(k) is not False for k in
                       ('activation_executed','production_authorized','startup_authorized'))):
            raise ValueError('restore verification rejected')
        stable()
        raw=execute('python','-c',
                    'import sys; from pathlib import Path; p=Path(sys.argv[1]); '
                    'assert 0<p.stat().st_size<=134217728; '
                    'sys.stdout.buffer.write(p.read_bytes())',archive)
        second=execute('sha256sum',archive).decode().split()
        digest=hashlib.sha256(raw).hexdigest()
        if (not 0<len(raw)<=MAX_ENCRYPTED_BYTES or first!=[digest,archive]
                or second!=[digest,archive]):
            raise ValueError('archive integrity mismatch')
        stable()
    finally:
        # Never target a replacement container by its mutable name.
        execute('rm','-f','--',archive)
        execute('rmdir','--',directory)
    stable()
    return raw,dict(status='PASS',scope='pinned_container_backup_capture',
                    container_id=cid,started_at=before[1],image_id=manifest['image_id'],
                    archive_sha256=digest,restore_verified=True,cleanup_verified=True,
                    signed_attestation=False,activation_executed=False,
                    production_authorized=False,startup_authorized=False)
