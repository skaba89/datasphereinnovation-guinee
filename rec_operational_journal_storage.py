"""Private operational-contract storage, not an activation executor.
Caller must hold the cooperative deployment lock. Never use the rehearsal filename.
"""
import os
import secrets
from pathlib import Path
from rec_registry_reader import checked_dir,read_private,decode,LIMIT
from rec_transaction_journal import canonical
from rec_operational_journal_contract import validate,propose

NAME='operational-contract.json'

class Storage:
    def __init__(self,directory,*,owner=0):
        self.directory=Path(directory)
        self.owner=owner
    def __enter__(self):
        self.fd=os.open(self.directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            checked_dir(self.fd,self.owner)
        except BaseException:
            os.close(self.fd)
            raise
        return self
    def __exit__(self,*args):
        os.close(self.fd)
    def read(self):
        record=decode(read_private(self.fd,NAME,self.owner))
        validate(record)
        return record
    def _write(self,record,*,create):
        validate(record)
        raw=canonical(record)
        if len(raw)>LIMIT:
            raise ValueError('record too large')
        name='.operational-'+secrets.token_hex(16)
        fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=self.fd)
        try:
            with os.fdopen(fd,'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if create:
                os.link(name,NAME,src_dir_fd=self.fd,dst_dir_fd=self.fd,follow_symlinks=False)
            else:
                os.replace(name,NAME,src_dir_fd=self.fd,dst_dir_fd=self.fd)
            if create:
                os.unlink(name,dir_fd=self.fd)
            os.fsync(self.fd)
        finally:
            try:
                os.unlink(name,dir_fd=self.fd)
            except FileNotFoundError:
                pass
    def create(self,record):
        if validate(record)!='PREPARED':
            raise ValueError('initial state required')
        self._write(record,create=True)
        return self.read()
    def advance(self,*,transaction_id,expected_head,state,evidence_sha256):
        record=self.read()
        if record['transaction_id']!=transaction_id:
            raise ValueError('stale transaction')
        updated=propose(record,expected_head=expected_head,state=state,evidence_sha256=evidence_sha256)
        self._write(updated,create=False)
        return self.read()
