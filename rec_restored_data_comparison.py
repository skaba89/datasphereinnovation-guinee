"""Compare offline fixture databases, never access a running service's volume.
Counts and schema equality are not proof of row content equality.
"""
import sqlite3
from contextlib import closing
from pathlib import Path
from rec_isolated_sqlite_integrity import review as integrity
from rec_transaction_journal import digest

PRAGMAS=('user_version','application_id','encoding')

def schema_objects(path):
    if integrity(path)['status']!='PASS':
        raise ValueError('integrity')
    with closing(sqlite3.connect(Path(path).as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        return {(kind,name):(table,sql) for kind,name,table,sql in
                db.execute('SELECT type,name,tbl_name,sql FROM sqlite_master')}

def measure(path):
    if integrity(path)['status']!='PASS':
        raise ValueError('integrity')
    with closing(sqlite3.connect(Path(path).as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        schema=db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite\\_%' ESCAPE '\\' ORDER BY type,name").fetchall()
        counts={}
        for kind,name,_,sql in schema:
            if kind=='table':
                if sql is None or sql.lstrip().upper().startswith('CREATE VIRTUAL'):
                    raise ValueError('unsupported table')
                counts[name]=db.execute('SELECT COUNT(*) FROM "'+name.replace('"','""')+'"').fetchone()[0]
        pragmas={name:db.execute('PRAGMA '+name).fetchone()[0] for name in PRAGMAS}
        return dict(pragmas=pragmas,schema_sha256=digest(schema),counts_sha256=digest(counts),table_count=len(counts))

def review(source,target):
    result=dict(status='BLOCKED',scope='offline_restored_data_comparison',operational_permit=False,
                production_authorized=False,live_data_integrity_verified=False,row_content_verified=False)
    try:
        if Path(source).resolve()==Path(target).resolve():
            return result
        a,b=measure(source),measure(target)
        if a!=b or measure(source)!=a or measure(target)!=b:
            return result
        result.update(status='PASS',**a)
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        pass
    return result
