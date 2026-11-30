"""Compare stable offline database copies; not an archive provenance or live-data proof."""
import hashlib
from pathlib import Path
from rec_isolated_sqlite_integrity import review as integrity
from rec_offline_row_content import review as content
from rec_transaction_journal import digest

def fingerprint(path):
    if integrity(path)['status']!='PASS':
        raise ValueError('integrity')
    p=Path(path)
    before=p.stat()
    h=hashlib.sha256()
    with p.open('rb') as stream:
        for chunk in iter(lambda:stream.read(65536),b''):
            h.update(chunk)
    after=p.stat()
    if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns):
        raise ValueError('file drift')
    return h.hexdigest()

def review(source,target,*,expected_source_sha256,expected_target_sha256):
    result=dict(status='BLOCKED',scope='independent_offline_restore_comparison',operational_permit=False,production_authorized=False,archive_provenance_verified=False,live_data_integrity_verified=False)
    try:
        a,b=fingerprint(source),fingerprint(target)
        if (a,b)!=(expected_source_sha256,expected_target_sha256):
            return result
        proof=content(source,target)
        if proof['status']!='PASS' or proof['row_content_verified'] is not True:
            return result
        if (fingerprint(source),fingerprint(target))!=(a,b):
            return result
        result.update(status='PASS',evidence_sha256=digest([a,b,proof]),row_count=proof['row_count'])
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
