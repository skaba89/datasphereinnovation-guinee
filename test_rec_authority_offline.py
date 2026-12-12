"""Portable tests: run on Linux and on the Windows operator host."""
import base64
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest import mock
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
import rec_authority_offline as tool
import rec_authority_revocation as revocation
import rec_operational_approval
import rec_signed_approval
from prod_authorization import canonical
from rec_operational_authority_loader import FILES
from rec_signed_business_evidence import review as business_review
from rec_transaction_journal import digest

PASS='Synthetic-unit-passphrase-'+'0123456789'
VERIFIERS=dict(rehearsal=rec_signed_approval,operational=rec_operational_approval)


def value(name,pattern,letter='a'):
    if name=='key_generation':
        return '000001'
    length=int(pattern.split('{')[1].split('}')[0])
    letter='b' if name.startswith('target') else letter
    return ('sha256:' if pattern.startswith('sha256') else '')+letter*length


def request(kind):
    if kind=='business':
        return dict(environment='REC',transaction_id='a'*32,release_id='b'*40,journal_head='c'*64,
                    generation_sha256='d'*64,checks=dict.fromkeys(tool.CHECKS,True),production_authorized=False)
    return {n:value(n,p) for n,p in tool.TYPES[kind][2].items() if n!='nonce'}


class Base(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.private,self.public=self.root/'private',self.root/'public'
        self.private.mkdir(mode=0o700)
        self.public.mkdir()
        self.answers=mock.patch.object(tool.getpass,'getpass',return_value=PASS)
        self.getpass=self.answers.start()
        self.addCleanup(self.answers.stop)
        tty=mock.patch.object(tool.sys,'stdin',mock.Mock(isatty=lambda:True))
        tty.start()
        self.addCleanup(tty.stop)
        markers=mock.patch.object(tool,'VPS_MARKERS',())
        markers.start()
        self.addCleanup(markers.stop)
        fast=mock.patch.object(tool,'ITERATIONS',2048)
        fast.start()
        self.addCleanup(fast.stop)
        self.count=0

    def key(self,role):
        return self.private/(role+'.pem')

    def keygen(self,*roles):
        return {r:tool.keygen(r,self.key(r),self.public) for r in roles or FILES}

    def sign(self,kind,body=None,*,role=None,minutes=10,ask=lambda prompt:prompt.split('"')[1]):
        self.count+=1
        source=self.root/('request-%d.json'%self.count)
        source.write_text(json.dumps(request(kind) if body is None else body))
        self.output=self.root/('envelope-%d.json'%self.count)
        return tool.sign(kind,source,self.key(role or tool.TYPES[kind][0]),self.public,self.output,
                         minutes=minutes,ask=ask,show=lambda text:None)

    def verify(self,kind,envelope,pins,now=None,expected=None):
        public=(self.public/FILES[kind][0]).read_bytes()
        extra=dict(rehearsal_pin=pins['rehearsal']) if kind=='operational' else {}
        module=VERIFIERS[kind]
        return module.verify(envelope,public,approved_pin=pins[kind],now=now,
            expected=expected or {k:envelope['payload'][k] for k in module.PATTERNS},**extra)


class KeyTests(Base):
    def test_encrypted_key_and_public_material(self):
        pin=self.keygen('business')['business']
        raw=self.key('business').read_bytes()
        self.assertTrue(raw.startswith(b'-----BEGIN ENCRYPTED PRIVATE KEY-----'))
        self.assertNotIn(PASS.encode(),raw)
        with self.assertRaises(TypeError):
            serialization.load_pem_private_key(raw,password=None)
        public=(self.public/'rec-business-public.raw').read_bytes()
        self.assertEqual(tool.public_of(serialization.load_pem_private_key(raw,password=PASS.encode())),public)
        self.assertEqual(hashlib.sha256(public).hexdigest(),pin)
        self.assertEqual((self.public/'rec-business-pin.sha256').read_bytes(),pin.encode()+b'\n')
        if os.name=='posix':
            self.assertEqual(self.key('business').stat().st_mode&0o777,0o600)

    def test_key_derivation_strength_and_standard_decoding(self):
        with mock.patch.object(tool,'ITERATIONS',1000000):
            key=Ed25519PrivateKey.generate()
            for secret in (PASS.encode(),'Phrase secr\u00e8te synth\u00e9tique'.encode()):
                raw=tool.encrypted_pkcs8(key,secret)
                blob=base64.b64decode(b''.join(raw.splitlines()[1:-1]))
                self.assertIn(b'\x02\x03\x0f\x42\x40',blob)
                self.assertEqual(tool.public_of(tool.unlock(raw,secret)),tool.public_of(key))
                with self.assertRaises(tool.Refused):
                    tool.unlock(raw,secret+b'x')
        other=tool.encrypted_pkcs8(key,secret)
        self.assertNotEqual(raw,other)

    def test_default_iterations(self):
        done=subprocess.run([sys.executable,'-c','import rec_authority_offline as t;print(t.ITERATIONS)'],
            cwd=Path(tool.__file__).parent,capture_output=True,text=True,timeout=60)
        self.assertEqual(done.stdout.strip(),'1000000')

    def test_every_target_refuses_overwrite(self):
        names=[self.private/'rehearsal.pem',self.private/'rehearsal.pem.nonces']
        names+=[self.public/n for n in FILES['rehearsal']]
        for path in names:
            path.write_bytes(b'existing')
            with self.assertRaisesRegex(tool.Refused,'ecrasement'):
                self.keygen('rehearsal')
            self.assertEqual(path.read_bytes(),b'existing')
            path.unlink()
            self.assertEqual(sum(p.is_file() for p in self.root.rglob('*')),0)

    def test_passphrase_rules(self):
        for answers in ([PASS,PASS+'x'],['short']*2,['a'*40]*2,['']*2):
            self.getpass.side_effect=answers
            with self.assertRaises(tool.Refused):
                self.keygen('rehearsal')
        self.getpass.side_effect=tool.getpass.GetPassWarning()
        with self.assertRaisesRegex(tool.Refused,'masquee'):
            self.keygen('rehearsal')
        self.assertEqual(list(self.private.iterdir()),[])

    def test_non_terminal_refused(self):
        with mock.patch.object(tool.sys,'stdin',mock.Mock(isatty=lambda:False)):
            with self.assertRaisesRegex(tool.Refused,'terminal'):
                self.keygen('rehearsal')

    def test_same_directory_git_and_vps_refused(self):
        with self.assertRaisesRegex(tool.Refused,'distincts'):
            tool.keygen('rehearsal',self.private/'k.pem',self.private)
        (self.root/'.git').mkdir()
        with self.assertRaisesRegex(tool.Refused,'Git'):
            self.keygen('rehearsal')
        (self.root/'.git').rmdir()
        with mock.patch.object(tool,'VPS_MARKERS',(self.root,)):
            with self.assertRaisesRegex(tool.Refused,'VPS'):
                self.keygen('rehearsal')

    def test_fingerprint(self):
        pin=self.keygen('rehearsal')['rehearsal']
        path=self.public/FILES['rehearsal'][0]
        self.assertEqual(tool.fingerprint(path,expect=pin),pin)
        with self.assertRaises(tool.Refused):
            tool.fingerprint(path,expect='0'*64)
        path.write_bytes(b'x'*33)
        with self.assertRaises(tool.Refused):
            tool.fingerprint(path)

    @unittest.skipUnless(os.name=='posix','POSIX modes')
    def test_posix_permissions(self):
        self.keygen()
        self.key('rehearsal').chmod(0o640)
        with self.assertRaisesRegex(tool.Refused,'permissions'):
            self.sign('rehearsal')
        self.private.chmod(0o755)
        with self.assertRaisesRegex(tool.Refused,'0700'):
            tool.keygen('rehearsal',self.private/'other.pem',self.root)


class SignTests(Base):
    def setUp(self):
        super().setUp()
        self.pins=self.keygen()

    def test_round_trip_existing_verifiers(self):
        nonces=set()
        for kind in VERIFIERS:
            envelope=self.sign(kind)
            self.assertEqual(json.loads(self.output.read_bytes()),envelope)
            self.assertEqual(self.verify(kind,envelope,self.pins)['status'],'PASS')
            nonces.add(envelope['payload']['nonce'])
        self.assertEqual(len(nonces),2)

    def test_operational_nonce_is_an_expected_binding(self):
        body=dict(request('operational'),nonce='7'*64)
        envelope=self.sign('operational',body)
        self.assertEqual(envelope['payload']['nonce'],'7'*64)
        self.assertEqual(self.verify('operational',envelope,self.pins,expected=body)['status'],'PASS')
        self.assertEqual(self.verify('operational',envelope,self.pins,expected=dict(body,nonce='8'*64))['status'],'FAIL')

    def test_round_trip_business(self):
        envelope=self.sign('business')
        report=envelope['payload']['report']
        args=dict(trusted_pin=self.pins['business'],operational_pin=self.pins['operational'],
            rehearsal_pin=self.pins['rehearsal'],
            expected=dict({k:report[k] for k in tool.BUSINESS_BINDINGS},expected_sha256=digest(report)))
        public=(self.public/FILES['business'][0]).read_bytes()
        self.assertEqual(business_review(envelope,public,**args)['status'],'PASS')
        envelope['payload']['report']['checks']['cms_read']=1
        self.assertEqual(business_review(envelope,public,**args)['status'],'BLOCKED')

    def test_rollback_exact_contract(self):
        envelope=self.sign('rollback')
        payload=envelope['payload']
        self.assertEqual(set(payload),{'schema','purpose','environment','issued_at','expires_at','transaction_id',
            'source','target','source_image_id','target_image_id','journal_head','container_id',
            'source_config_sha256','target_config_sha256','volume_sha256','nonce'})
        self.assertEqual((payload['schema'],payload['purpose'],payload['environment']),
                         (1,'DSIG-REC-OPERATIONAL-ROLLBACK-V1','REC'))
        Ed25519PublicKey.from_public_bytes((self.public/FILES['operational'][0]).read_bytes()).verify(
            base64.b64decode(envelope['signature'],validate=True),canonical(payload))
        with self.assertRaisesRegex(tool.Refused,'source_image_id'):
            self.sign('rollback',dict(request('rollback'),target_image_id='sha256:'+'a'*64))
        self.assertFalse(tool.check('rollback',dict(envelope,payload=dict(payload,nonce='0'*64)),
                                    tool.authorities(self.public)))

    def test_expired_and_not_yet_valid(self):
        for kind in VERIFIERS:
            envelope=self.sign(kind,minutes=1)
            issued=tool.datetime.strptime(envelope['payload']['issued_at'],'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
            for delta,status in ((0,'PASS'),(59,'PASS'),(60,'FAIL'),(-1,'FAIL')):
                self.assertEqual(self.verify(kind,envelope,self.pins,now=issued+timedelta(seconds=delta))['status'],status)

    def test_validity_is_bounded(self):
        for minutes in (0,-1,11,True,1.5):
            with self.assertRaisesRegex(tool.Refused,'validite'):
                self.sign('rehearsal',minutes=minutes)

    def test_tampering(self):
        for kind in VERIFIERS:
            envelope=self.sign(kind)
            for name in VERIFIERS[kind].PATTERNS:
                old=envelope['payload'][name]
                changed=dict(envelope,payload=dict(envelope['payload'],**{name:old[:-1]+('0' if old[-1]!='0' else '1')}))
                self.assertEqual(self.verify(kind,changed,self.pins)['status'],'FAIL',name)

    def test_wrong_role_key_and_cross_type(self):
        with self.assertRaisesRegex(tool.Refused,'role operational'):
            self.sign('operational',role='rehearsal')
        self.assertFalse(self.output.exists())
        envelope=self.sign('rollback')
        self.assertEqual(rec_operational_approval.verify(envelope,(self.public/FILES['operational'][0]).read_bytes(),
            approved_pin=self.pins['operational'],rehearsal_pin=self.pins['rehearsal'],expected=request('operational'))['status'],'FAIL')

    def test_same_key_for_two_roles(self):
        for a,b in zip(FILES['rehearsal'],FILES['business']):
            (self.public/b).write_bytes((self.public/a).read_bytes())
        with self.assertRaisesRegex(tool.Refused,'plusieurs roles'):
            self.sign('operational')

    def test_pin_mismatch_and_missing_role(self):
        (self.public/FILES['business'][1]).write_bytes(b'0'*64+b'\n')
        with self.assertRaisesRegex(tool.Refused,'invalide'):
            self.sign('rehearsal')
        (self.public/FILES['business'][1]).unlink()
        with self.assertRaises(FileNotFoundError):
            self.sign('rehearsal')

    def test_strict_requests(self):
        for kind in ('rehearsal','operational','rollback'):
            good=request(kind)
            for bad in (dict(good,extra='x'),{k:v for k,v in good.items() if k!='journal_head'},
                        dict(good,target=good['source']),dict(good,journal_head='A'*64),dict(good,nonce=1),
                        dict(good,nonce='a'*63),dict(good,source='a'*40+'\n'),dict(good,schema=1),[],'text'):
                with self.assertRaises(tool.Refused):
                    self.sign(kind,bad)
        report=request('business')
        for bad in (dict(report,production_authorized=True),dict(report,environment='PROD'),dict(report,extra=1),
                    dict(report,checks=dict(report['checks'],cms_read=False)),dict(report,checks={})):
            with self.assertRaises(tool.Refused):
                self.sign('business',bad)
        source=self.root/'duplicate.json'
        source.write_text('{"source":"a","source":"b"}')
        with self.assertRaisesRegex(tool.Refused,'JSON'):
            tool.sign('rehearsal',source,self.key('rehearsal'),self.public,self.root/'x',ask=lambda p:'',show=len)

    def test_human_confirmation_precedes_passphrase(self):
        self.getpass.reset_mock()
        for answer in ('','oui','SIGNER OPERATIONAL aaaaaaaa'):
            with self.assertRaisesRegex(tool.Refused,'annulee'):
                self.sign('rehearsal',ask=lambda prompt:answer)
        self.getpass.assert_not_called()

    def test_wrong_passphrase(self):
        self.getpass.return_value='Another-synthetic-passphrase'
        with self.assertRaisesRegex(tool.Refused,'dechiffrement'):
            self.sign('rehearsal')

    def test_unencrypted_key_refused(self):
        self.key('rehearsal').write_bytes(Ed25519PrivateKey.generate().private_bytes(
            serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        with self.assertRaisesRegex(tool.Refused,'non chiffree'):
            self.sign('rehearsal')

    def test_nonce_never_signed_twice_even_across_types(self):
        self.sign('operational',dict(request('operational'),nonce='5'*64))
        with self.assertRaisesRegex(tool.Refused,'nonce'):
            self.sign('rollback',dict(request('rollback'),nonce='5'*64))
        tool.nonce_log(self.key('operational')).unlink()
        with self.assertRaises(FileNotFoundError):
            self.sign('operational')

    def test_output_never_overwritten(self):
        source=self.root/'r.json'
        source.write_text(json.dumps(request('rehearsal')))
        output=self.root/'kept'
        output.write_bytes(b'kept')
        with self.assertRaisesRegex(tool.Refused,'ecrasement'):
            tool.sign('rehearsal',source,self.key('rehearsal'),self.public,output)
        self.assertEqual(output.read_bytes(),b'kept')

    def test_revoked_pin_and_damaged_list(self):
        raw=revocation.genesis('2026-01-01T00:00:00Z')
        path=self.public/revocation.NAME
        path.write_bytes(raw)
        self.sign('rehearsal')
        path.write_bytes(raw+revocation.entry(revocation.parse(raw),role='rehearsal',reason='compromise',
                         pin=self.pins['rehearsal'],revoked_at='2026-01-02T00:00:00Z'))
        with self.assertRaisesRegex(tool.Refused,'revoquee'):
            self.sign('rehearsal')
        path.write_bytes(b'')
        with self.assertRaisesRegex(tool.Refused,'invalide'):
            self.sign('rehearsal')

    def test_summary_shows_every_binding(self):
        for kind in tool.TYPES:
            body=request(kind)
            text=tool.summary(kind,body,'f'*64,10)
            for name,item in body.items():
                if name!='checks':
                    self.assertIn(str(item),text)


class CommandTests(Base):
    def run_main(self,*args):
        out,err=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            code=tool.main([str(a) for a in args])
        return code,out.getvalue()+err.getvalue()

    def test_passphrase_and_private_key_never_printed(self):
        for role in FILES:
            code,text=self.run_main('keygen','--role',role,'--key',self.key(role),'--public-dir',self.public)
            self.assertEqual(code,0,text)
            self.assertNotIn(PASS,text)
        source=self.root/'r.json'
        source.write_text(json.dumps(request('operational')))
        with mock.patch('builtins.input'):
            args=('sign','--type','operational','--request',source,'--key',self.key('operational'),
                  '--public-dir',self.public,'--output',self.root/'e.json')
            tool.sign.__kwdefaults__['ask'],old=(lambda p:p.split('"')[1]),tool.sign.__kwdefaults__['ask']
            try:
                code,text=self.run_main(*args)
                again=self.run_main(*args)
            finally:
                tool.sign.__kwdefaults__['ask']=old
        self.assertEqual((code,again[0]),(0,1),text)
        key=serialization.load_pem_private_key(self.key('operational').read_bytes(),password=PASS.encode())
        seed=key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())
        everything=(text+again[1]).encode()+b''.join(p.read_bytes() for p in self.root.rglob('*') if p.is_file())
        for secret in (PASS.encode(),seed,seed.hex().encode(),base64.b64encode(seed)):
            self.assertNotIn(secret,everything)

    def test_no_passphrase_option_and_no_stdin_passphrase(self):
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            tool.main(['keygen','--role','rehearsal','--key','k','--public-dir','p','--passphrase','x'])
        done=subprocess.run([sys.executable,str(Path(tool.__file__)),'keygen','--role','rehearsal','--key',
            str(self.key('rehearsal')),'--public-dir',str(self.public)],input=PASS+'\n'+PASS+'\n',
            capture_output=True,text=True,timeout=60)
        self.assertEqual(done.returncode,1)
        self.assertIn('REFUSE',done.stderr)
        self.assertNotIn(PASS,done.stdout+done.stderr)
        self.assertEqual(list(self.private.iterdir()),[])

    @unittest.skipUnless(os.name=='posix','pseudo terminal')
    def test_real_terminal_hides_passphrase(self):
        import pty
        import select
        pid,fd=pty.fork()
        if pid==0:
            os.execv(sys.executable,[sys.executable,str(Path(tool.__file__)),'keygen','--role','rehearsal',
                                    '--key',str(self.key('rehearsal')),'--public-dir',str(self.public)])
        seen,sent=b'',0
        with contextlib.suppress(OSError):
            while select.select([fd],[],[],30)[0]:
                part=os.read(fd,4096)
                if not part:
                    break
                seen+=part
                if sent==0 and b'Nouvelle phrase secrete : ' in seen or sent==1 and b'Confirmer la phrase secrete : ' in seen:
                    os.write(fd,PASS.encode()+b'\n')
                    sent+=1
        os.close(fd)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid,0)[1]),0,seen)
        self.assertIn(b'EMPREINTE rehearsal',seen)
        self.assertNotIn(PASS.encode(),seen)


if __name__=='__main__':
    unittest.main()
