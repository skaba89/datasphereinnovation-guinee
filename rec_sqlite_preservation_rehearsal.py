"""Disposable SQLite compatibility fixture, never accepts real data paths."""
import sqlite3
import tempfile
from pathlib import Path
from contextlib import closing

def exercise(*, incompatible=False):
    if type(incompatible) is not bool:
        raise ValueError('invalid fixture selector')
    result=dict(status='BLOCKED',scope='synthetic_sqlite_preservation',
                rollback_executed=False,data_restore_executed=False,
                production_authorized=False,real_data_verified=False)
    with tempfile.TemporaryDirectory(prefix='dsig-rollback-fixture-') as tmp:
        path=Path(tmp)/'current.sqlite3'
        with closing(sqlite3.connect(path)) as db:
            db.execute('PRAGMA foreign_keys=ON')
            with db:
                db.execute('CREATE TABLE parent(id INTEGER PRIMARY KEY)')
                db.execute('CREATE TABLE business(id INTEGER PRIMARY KEY,parent_id INTEGER REFERENCES parent(id),value TEXT NOT NULL)')
                db.execute('INSERT INTO parent VALUES (1)')
                db.execute("INSERT INTO business VALUES (1,1,'before')")
                db.execute("INSERT INTO business VALUES (2,1,'after')")
                if incompatible:
                    db.execute('ALTER TABLE business RENAME COLUMN value TO renamed')
        with closing(sqlite3.connect(path)) as current, closing(sqlite3.connect(':memory:')) as copy:
            current.backup(copy)
            try:
                if copy.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or copy.execute('PRAGMA foreign_key_check').fetchall():
                    return result
                rows=copy.execute('SELECT id,value FROM business ORDER BY id').fetchall()
                if rows!=[(1,'before'),(2,'after')]:
                    return result
                with copy:
                    copy.execute("INSERT INTO business VALUES (3,1,'probe')")
                if copy.execute('SELECT count(*) FROM business').fetchone()!=(3,):
                    return result
                if current.execute('SELECT id,value FROM business ORDER BY id').fetchall()!=rows:
                    return result
                result.update(status='PASS',fixture_preserved=True,post_promotion_write_preserved=True)
            except sqlite3.Error:
                pass
    return result
