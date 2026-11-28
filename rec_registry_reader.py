"""Read-only REC registry adapter. No activation or Docker operations."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from rec_promotion_plan import manifest_config, plan

SHA = r'[0-9a-f]{40}'
LIMIT = 4 * 1024 * 1024


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique_pairs)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_dir(fd, owner):
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != owner or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError('unsafe registry directory')


def read_private(fd, name, owner):
    if '/' in name or name in ('', '.', '..'):
        raise ValueError('invalid filename')
    child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(child, 'rb') as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != owner
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1
                or info.st_size > LIMIT):
            raise ValueError('unsafe registry file')
        raw = source.read(LIMIT + 1)
        if len(raw) > LIMIT or len(raw) != info.st_size:
            raise ValueError('invalid file length')
        return raw


class Registry:
    def __init__(self, root, *, owner=0):
        self.root = Path(root)
        self.owner = owner
        self.fd = None

    def __enter__(self):
        self.fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            checked_dir(self.fd, self.owner)
        except BaseException:
            os.close(self.fd)
            self.fd = None
            raise
        return self

    def __exit__(self, *args):
        os.close(self.fd)
        self.fd = None

    def active(self):
        raw = read_private(self.fd, 'active.json', self.owner)
        data = decode(raw)
        if (set(data) != {'schema_version','active_release','previous_release','environment','production_authorized'}
                or type(data['schema_version']) is not int or data['schema_version'] != 1
                or data['environment'] != 'REC' or data['production_authorized'] is not False
                or not re.fullmatch(SHA, data['active_release'])
                or (data['previous_release'] is not None and
                    (not re.fullmatch(SHA, data['previous_release']) or data['previous_release'] == data['active_release']))):
            raise ValueError('invalid active pointer')
        return data, raw

    def release(self, revision):
        if not re.fullmatch(SHA, revision):
            raise ValueError('invalid revision')
        fd = os.open(revision, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self.fd)
        try:
            checked_dir(fd, self.owner)
            config = read_private(fd, 'compose.approved.json', self.owner)
            raw = read_private(fd, 'manifest.json', self.owner)
            checksums = read_private(fd, 'SHA256SUMS', self.owner)
            expected = (sha(config) + '  compose.approved.json\n' + sha(raw) + '  manifest.json\n').encode()
            if checksums != expected:
                raise ValueError('registry checksum mismatch')
            manifest = decode(raw)
            decode(config)
            if manifest['release_id'] != revision:
                raise ValueError('release directory mismatch')
            manifest_config(manifest, config)
            return manifest, config
        finally:
            os.close(fd)

    def inventory(self):
        active, snapshot = self.active()
        revisions = sorted(name for name in os.listdir(self.fd) if name != 'active.json')
        entries = []
        for revision in revisions:
            manifest, _ = self.release(revision)
            entries.append({'release_id': revision, 'image_id': manifest['image_id'],
                            'active': revision == active['active_release']})
        if active['active_release'] not in revisions or (active['previous_release'] is not None and active['previous_release'] not in revisions):
            raise ValueError('unregistered pointer')
        if self.active()[1] != snapshot:
            raise ValueError('active pointer changed')
        return entries

    def simulate(self, target, qualification_raw, ci_raw, image_report):
        active, snapshot = self.active()
        before, before_config = self.release(active['active_release'])
        after, after_config = self.release(target)
        decode(qualification_raw)
        decode(ci_raw)
        result = plan(before, before_config, after, after_config, qualification_raw, ci_raw, image_report)
        if (self.active()[1] != snapshot or self.release(active['active_release']) != (before, before_config)
                or self.release(target) != (after, after_config)):
            raise ValueError('registry changed during simulation')
        return result
