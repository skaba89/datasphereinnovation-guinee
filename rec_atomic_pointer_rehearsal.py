"""Exercise atomic pointer replacement ONLY inside an internally created fixture.

No caller-provided filesystem paths, no installed registry access, no Docker.
"""
import os
import tempfile
from pathlib import Path
from rec_transaction_journal import canonical
from rec_registry_reader import sha,decode

def rehearse(*,stale=False,interrupt=False):
    if type(stale) is not bool or type(interrupt) is not bool:
        raise ValueError('invalid fixture selector')
    result=dict(status='BLOCKED',scope='synthetic_atomic_pointer_rehearsal',
                installed_registry_modified=False,production_authorized=False,
                activation_executed=False,operational_permit=False)
    with tempfile.TemporaryDirectory(prefix='dsig-pointer-fixture-') as directory:
        root=Path(directory)
        active=root/'active.json'
        original=canonical(dict(schema_version=1,active_release='a'*40,
            previous_release=None,environment='REC',production_authorized=False))
        proposed=canonical(dict(schema_version=1,active_release='b'*40,
            previous_release='a'*40,environment='REC',production_authorized=False))
        fd=os.open(active,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as stream:
            stream.write(original)
            stream.flush()
            os.fsync(stream.fileno())
        expected=sha(original) if not stale else '0'*64
        temp=root/'.pointer-fixture'
        fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as stream:
            stream.write(proposed)
            stream.flush()
            os.fsync(stream.fileno())
        if interrupt or sha(active.read_bytes())!=expected:
            result['original_preserved']=active.read_bytes()==original
            return result
        os.replace(temp,active)
        fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        if active.read_bytes()==proposed and decode(active.read_bytes())['previous_release']=='a'*40:
            result.update(status='PASS',fixture_pointer_updated=True,
                          previous_release_preserved=True)
    return result
