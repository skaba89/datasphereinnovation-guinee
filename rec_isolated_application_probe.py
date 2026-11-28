"""Synthetic application smoke probe for an isolated container only.

Run in a fresh private directory, on loopback with an ephemeral port.
Never reuse the configured application database or send external requests.
"""
import json
import os
import sqlite3
import secrets
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from contextlib import closing

if __name__=='__main__' and sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

from operations import verify,readonly,REQUIRED_TABLES
from rec_synthetic_business_probe import exercise


def probe(*,business=False):
    if type(business) is not bool or os.environ.get('DSIG_ENV')!='REC':
        raise ValueError('REC only')
    with tempfile.TemporaryDirectory(prefix='dsig-app-probe-') as directory:
        db=Path(directory)/'synthetic.sqlite3'
        env=dict(PATH='/usr/local/bin:/usr/bin:/bin',DSIG_ENV='REC',
                 DSIG_DB=str(db),PYTHONDONTWRITEBYTECODE='1',
                 DSIG_CONTAINER='0',HOME=directory)
        token=secrets.token_urlsafe(48)
        if business:
            env['DSIG_ADMIN_TOKEN']=token
        # Use the actual application handler and schema, with a loopback
        # server bound to an OS-assigned port. No workers or SMTP configuration.
        code="""import json,server
with server.connect(): pass
http=server.BoundedHTTPServer(('127.0.0.1',0),server.Handler)
print(json.dumps({'port':http.server_address[1]}),flush=True)
http.serve_forever()
"""
        child=subprocess.Popen([sys.executable,'-B','-c',code],
            cwd=Path(__file__).resolve().parent,env=env,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        try:
            import selectors
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout,selectors.EVENT_READ)
                if not selector.select(timeout=15):
                    raise TimeoutError('startup timeout')
                port=json.loads(child.stdout.readline(1024))['port']
            if type(port) is not int or not 1<=port<=65535:
                raise ValueError('invalid port')
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            def get(path):
                with opener.open('http://127.0.0.1:'+str(port)+path,timeout=3) as response:
                    if response.status!=200:
                        raise ValueError('HTTP rejected')
                    return json.loads(response.read(4096))
            health=get('/api/health')
            ready=get('/api/ready')
            if health!={'status':'ok','mode':'local'} or ready!={'status':'ready'}:
                raise ValueError('health or readiness rejected')
            verify(db)
            with closing(readonly(db)) as conn:
                tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not REQUIRED_TABLES<=tables or conn.execute('PRAGMA foreign_key_check').fetchall():
                    raise ValueError('schema rejected')
                if conn.execute('SELECT count(*) FROM requests').fetchone()!=(0,):
                    raise ValueError('unexpected data')
            result=dict(status='PASS',health=True,ready=True,schema=True,
                        sqlite_integrity=True,synthetic_data_only=True,
                        production_authorized=False,activation_executed=False)
            if business:
                result.update(exercise(opener,'http://127.0.0.1:'+str(port),token,
                                       lambda: closing(readonly(db))))
                verify(db)
                with closing(readonly(db)) as conn:
                    if conn.execute('PRAGMA foreign_key_check').fetchall():
                        raise ValueError('business integrity rejected')
            return result
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
            child.stdout.close()


if __name__=='__main__':
    try:
        print(json.dumps(probe()))
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error,subprocess.SubprocessError):
        print(json.dumps({'status':'BLOCKED','production_authorized':False,'activation_executed':False}))
        raise SystemExit(1)
