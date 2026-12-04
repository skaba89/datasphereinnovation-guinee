"""Read-only, separately anchored REC configuration history.

This reader does not create or activate revisions. The trusted anchor and
expected head must be obtained independently by the caller.
"""
import os
from rec_registry_reader import checked_dir, read_private, decode
from rec_config_revision_chain import validate_chain


def inspect_chain(directory, *, anchor_hash, anchor_generation,
                  expected_revision_id, expected_generation, owner=0):
    blocked = dict(status='BLOCKED', operational_permit=False,
                   activation_executed=False, production_authorized=False)
    try:
        if type(expected_generation) is not int or type(expected_revision_id) is not str:
            return blocked
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            checked_dir(fd, owner)
            raw = read_private(fd, 'revisions.json', owner)
            entries = decode(raw)
            result = validate_chain(anchor_hash, anchor_generation, entries)
            if (result['status'] != 'PASS'
                    or result['revision_id'] != expected_revision_id
                    or result['key_generation'] != expected_generation
                    or read_private(fd, 'revisions.json', owner) != raw):
                return blocked
            return result
        finally:
            os.close(fd)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        return blocked
