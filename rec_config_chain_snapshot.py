"""Create a private immutable rehearsal snapshot in a dedicated directory.

Never modifies the live registry, active pointer or existing revision history.
The external anchor remains the caller's responsibility. Not an authorization.
"""
import os
import secrets
from rec_registry_reader import checked_dir, LIMIT
from rec_transaction_journal import canonical
from rec_config_revision_chain import validate_chain


def create_snapshot(directory, *, anchor_hash, anchor_generation, entries, owner=0):
    result = validate_chain(anchor_hash, anchor_generation, entries)
    if result['status'] != 'PASS':
        raise ValueError('invalid revision chain')
    raw = canonical(entries)
    if len(raw) > LIMIT:
        raise ValueError('revision chain too large')
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    temp = '.snapshot-' + secrets.token_hex(16)
    created = False
    try:
        checked_dir(fd, owner)
        child = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        created = True
        with os.fdopen(child, 'wb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        # Exclusive publication: existing history is never overwritten.
        os.link(temp, 'revisions.json', src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        os.unlink(temp, dir_fd=fd)
        created = False
        os.fsync(fd)
        return result
    finally:
        try:
            if created:
                os.unlink(temp, dir_fd=fd)
        finally:
            os.close(fd)
