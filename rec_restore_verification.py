"""Verify an encrypted REC backup without publishing a plaintext restore.

The private temporary directory is owned by this invocation and cleaned on
normal completion or exceptions. SIGKILL/host failure is not covered.
"""
import os
import tempfile
from pathlib import Path

from operations import restore_isolated, verify


def verify_encrypted(source, *, active, served, temporary_root=None):
    if os.environ.get('DSIG_ENV') != 'REC':
        raise ValueError('REC required')
    source=Path(source).resolve(strict=True)
    active=Path(active).resolve(strict=True)
    served=Path(served).resolve(strict=True)
    if source==active or source.is_relative_to(served):
        raise ValueError('invalid backup source')
    with tempfile.TemporaryDirectory(prefix='dsig-verify-rec-',dir=temporary_root) as directory:
        candidate=Path(directory)/'verified.sqlite3'
        restore_isolated(source,candidate,active,served)
        verify(candidate)
    return dict(status='PASS',scope='isolated_backup_verification',
                plaintext_output_published=False,temporary_directory_cleaned=True,
                production_authorized=False,startup_authorized=False,
                activation_executed=False)
