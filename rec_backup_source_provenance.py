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

LEGACY_CONFIRMATION='Restauration isolée vérifiée.'


def verify_in_source(execute,archive,restored):
    """Verify with the pinned image's own CLI, as scripts/backup-rec.sh does.

    Releases older than the verify-only CLI (the REC source a30df6c5 among them) only offer
    --restore-isolated: same decryption, size limits, schema and integrity_check, written to a
    private path the caller removes. A failed probe or a failed modern verification never falls back.
    """
    usage=execute('python','server.py','--help').decode()
    if '--verify-encrypted-backup' in usage:
        report=json.loads(execute('python','server.py','--verify-encrypted-backup',archive))
        if (report.get('status')!='PASS' or report.get('scope')!='isolated_backup_verification'
                or report.get('temporary_directory_cleaned') is not True
                or report.get('plaintext_output_published') is not False
                or any(report.get(k) is not False for k in
                       ('activation_executed','production_authorized','startup_authorized'))):
            raise ValueError('restore verification rejected')
        return 'verify-encrypted-backup'
    if '--restore-isolated' not in usage:
        raise ValueError('unsupported backup verification CLI')
    if LEGACY_CONFIRMATION not in execute('python','server.py','--restore-isolated',archive,restored).decode():
        raise ValueError('restore verification rejected')
    return 'restore-isolated'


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
    restored=directory+'/restored.sqlite3'
    try:
        stable()
        execute('python','server.py','--backup-encrypted',archive)
        stable()
        first=execute('sha256sum',archive).decode().split()
        verify_in_source(execute,archive,restored)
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
        # The legacy path leaves a plaintext restore: removed with the archive, before rmdir.
        execute('rm','-f','--',archive,restored)
        execute('rmdir','--',directory)
    stable()
    return raw,dict(status='PASS',scope='pinned_container_backup_capture',
                    container_id=cid,started_at=before[1],image_id=manifest['image_id'],
                    archive_sha256=digest,restore_verified=True,cleanup_verified=True,
                    signed_attestation=False,activation_executed=False,
                    production_authorized=False,startup_authorized=False)
