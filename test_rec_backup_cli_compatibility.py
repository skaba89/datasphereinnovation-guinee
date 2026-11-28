"""Exercise the real backup shell script with a fake Docker executable."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT=Path(__file__).resolve().parent/'scripts'/'backup-rec.sh'
FAKE="""#!/usr/bin/env python3
import os,sys
from pathlib import Path
import hashlib
args=sys.argv[1:]
root=Path(os.environ['FAKE_ROOT'])
mode=os.environ['FAKE_MODE']
with (root/'calls').open('a') as f:f.write(' '.join(args)+'\\n')
if args[:2]==['container','inspect']:
    print('a'*64,'sha256:'+'b'*64,'start','running','dsig-rec','dsig')
    sys.exit(0)
if args[:2]!=['exec','a'*64]:sys.exit(91)
cmd=args[2:]
if cmd[:2]==['python','-c'] or cmd==['python','preflight.py']:sys.exit(0)
if cmd[0]=='mktemp':
    print('/tmp/dsig-backup.ABC12345')
elif cmd==['python','server.py','--help']:
    if mode=='probe_failure':sys.exit(2)
    if mode in ('modern','verify_failure'):print('--verify-encrypted-backup --restore-isolated')
    elif mode=='legacy':print('--restore-isolated')
    else:print('unsupported')
elif cmd[:3]==['python','server.py','--backup-encrypted']:
    pass
elif cmd[:3]==['python','server.py','--verify-encrypted-backup']:
    if mode=='verify_failure':sys.exit(1)
elif cmd[:3]==['python','server.py','--restore-isolated']:
    if mode!='legacy':sys.exit(93)
elif cmd[0]=='cat':
    sys.stdout.buffer.write(b'encrypted-fixture')
elif cmd[0]=='sha256sum':
    print(hashlib.sha256(b'encrypted-fixture').hexdigest(),cmd[1])
elif cmd[0] in ('rm','rmdir'):
    pass
else:sys.exit(92)
"""


class BackupCompatibilityTests(unittest.TestCase):
    def run_backup(self,mode):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            docker=root/'docker'
            docker.write_text(FAKE)
            docker.chmod(0o700)
            dest=root/'backups'
            env=dict(os.environ,PATH=str(root)+os.pathsep+os.environ['PATH'],
                     DSIG_BACKUP_DIR=str(dest),FAKE_ROOT=str(root),FAKE_MODE=mode)
            run=subprocess.run(['bash',str(SCRIPT)],env=env,capture_output=True,text=True,timeout=30)
            calls=(root/'calls').read_text()
            archives=list(dest.glob('*.dsigbak'))
            self.assertFalse(list(dest.glob('.partial.*')))
            if mode in ('modern','legacy'):
                self.assertEqual(run.returncode,0,run.stderr)
                self.assertEqual(len(archives),1)
                self.assertEqual(archives[0].read_bytes(),b'encrypted-fixture')
            else:
                self.assertNotEqual(run.returncode,0)
                self.assertFalse(archives)
            return calls

    def test_modern(self):
        calls=self.run_backup('modern')
        self.assertIn('server.py --verify-encrypted-backup /tmp/',calls)
        self.assertNotIn('server.py --restore-isolated /tmp/',calls)

    def test_legacy(self):
        calls=self.run_backup('legacy')
        self.assertIn('server.py --restore-isolated /tmp/',calls)
        self.assertNotIn('server.py --verify-encrypted-backup /tmp/',calls)

    def test_failed_probe(self):
        calls=self.run_backup('probe_failure')
        self.assertNotIn('server.py --restore-isolated /tmp/',calls)
        self.assertNotIn('server.py --verify-encrypted-backup /tmp/',calls)

    def test_no_fallback_after_failure(self):
        calls=self.run_backup('verify_failure')
        self.assertIn('server.py --verify-encrypted-backup /tmp/',calls)
        self.assertNotIn('server.py --restore-isolated /tmp/',calls)

    def test_unsupported(self):
        calls=self.run_backup('unsupported')
        self.assertNotIn('server.py --restore-isolated /tmp/',calls)
