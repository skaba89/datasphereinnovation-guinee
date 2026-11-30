"""Offline data comparison, excluding no user tables. No live volume access."""
import hashlib
import sqlite3
import struct
from pathlib import Path
from contextlib import closing
from rec_isolated_sqlite_integrity import review as integrity
from rec_restored_data_comparison import review as structure
from rec_transaction_journal import digest

def encode(value):
    if value is None:
        kind,raw=b'n',b''
    elif type(value) is int:
        kind,raw=b'i',str(value).encode()
    elif type(value) is float:
        kind,raw=b'f',struct.pack('>d',value)
    elif type(value) is str:
        kind,raw=b's',value.encode('utf-8','surrogateescape')
    elif type(value) is bytes:
        kind,raw=b'b',value
    else:
        raise ValueError('unsupported value')
    return kind+struct.pack('>Q',len(raw))+raw

def rowid_alias(db,name):
    columns={row[0].lower() for row in db.execute('SELECT name FROM pragma_table_xinfo(?)',(name,))}
    for alias in ('rowid','_rowid_','oid'):
        if alias not in columns:
            try:
                db.execute('SELECT '+alias+' FROM "'+name.replace('"','""')+'" LIMIT 0')
                return alias
            except sqlite3.OperationalError:
                return None  # WITHOUT ROWID
    return None

def tables(path,*,rowids=False):
    return scan(path,rowids)[0]

def measure(path,*,rowids=False):
    found,total=scan(path,rowids)
    return dict(content_sha256=digest(found),row_count=total)

def scan(path,rowids):
    if integrity(path)['status']!='PASS':
        raise ValueError('integrity')
    p=Path(path)
    before=p.stat()
    found={}
    total=0
    with closing(sqlite3.connect(p.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        # TEXT may hold invalid UTF-8: compare its bytes instead of failing to decode.
        db.text_factory=lambda raw: raw.decode('utf-8','surrogateescape')
        for name,sql in db.execute("SELECT name,sql FROM sqlite_master WHERE type='table' ORDER BY name"):
            if not sql or sql.lstrip().upper().startswith('CREATE VIRTUAL'):
                raise ValueError('unsupported table')
            alias=rowid_alias(db,name) if rowids else None
            rows=[]
            for row in db.execute('SELECT '+(alias+',' if alias else '')+'* FROM "'+name.replace('"','""')+'"'):
                total+=1
                if total>250000:
                    raise ValueError('fixture row limit')
                h=hashlib.sha256()
                for value in row:
                    h.update(encode(value))
                rows.append(h.hexdigest())
            found[name]=digest(sorted(rows))
    after=p.stat()
    if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns):
        raise ValueError('file drift')
    return found,total

def review(source,target):
    result=dict(status='BLOCKED',scope='offline_row_content_comparison',production_authorized=False,
                operational_permit=False,live_data_integrity_verified=False,row_content_verified=False)
    try:
        if structure(source,target)['status']!='PASS':
            return result
        a,b=measure(source),measure(target)
        if a==b and measure(source)==a and measure(target)==b:
            result.update(status='PASS',row_content_verified=True,**a)
    except (OSError,ValueError,TypeError,sqlite3.Error,UnicodeError,OverflowError):
        pass
    return result
