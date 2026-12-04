"""Exclusive rehearsal nonce reservation; no signature or operational authority.

Caller must verify signed evidence first and hold the existing deployment lock.
An ambiguous durability failure must stop the rehearsal; never delete a receipt
to retry. Receipt directories must be preprovisioned and protected externally.
"""
import os
import re
from rec_registry_reader import checked_dir
from rec_transaction_journal import canonical


def reserve_nonce(directory, nonce, evidence_sha256, *, owner=0):
    if any(type(v) is not str or not re.fullmatch(r'[0-9a-f]{64}', v)
           for v in (nonce, evidence_sha256)):
        raise ValueError('invalid nonce receipt identity')
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        checked_dir(fd, owner)
        receipt = nonce + '.json'
        child = os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                        0o600, dir_fd=fd)
        # Once reserved, leave the file even on failure, so retry fails closed.
        with os.fdopen(child, 'wb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(canonical(dict(schema_version=1, nonce=nonce,
                                        evidence_sha256=evidence_sha256,
                                        scope='REC_REHEARSAL')))
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(fd)
        return dict(status='RESERVED', operational_permit=False,
                    activation_executed=False, production_authorized=False)
    finally:
        os.close(fd)
