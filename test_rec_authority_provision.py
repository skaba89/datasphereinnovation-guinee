import contextlib
import hashlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest import mock
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import rec_approval_replay
import rec_authority_offline as tool
import rec_authority_provision as provision
import rec_authority_revocation as revocation
import rec_operational_consumption
import rec_operational_ledger
from rec_operational_authority_loader import FILES,load,load_all


class Base(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.owner=os.getuid()
        for name in ('authorities','revocations','ledgers','incoming'):
            (self.root/name).mkdir(mode=0o700)
        self.source,self.revocations=self.root/'incoming',self.root/'revocations'
        self.ledgers,self.target=self.root/'ledgers',self.root/'authorities'/'gen-0001'
        self.keys={role:Ed25519PrivateKey.generate() for role in FILES}
        self.pins=self.material(self.keys)
        self.head=provision.init_revocations(self.revocations,owner=self.owner)['revocation_head']

    def material(self,keys):
        pins={}
        for role,key in keys.items():
            public=tool.public_of(key)
            pins[role]=tool.pin_of(public)
            (self.source/FILES[role][0]).write_bytes(public)
            (self.source/FILES[role][1]).write_bytes(pins[role].encode()+b'\n')
        return pins

    def install(self,target=None,pins=None):
        return provision.install(self.source,target or self.target,self.revocations,pins or self.pins,owner=self.owner)

    def revoke(self,role='business',pin=None,reason='compromise'):
        return provision.revoke(self.revocations,role,pin or self.pins[role],reason,owner=self.owner)

    def review(self,**extra):
        return revocation.review(self.revocations,self.pins,self.owner,**extra)


class InstallTests(Base):
    def test_install_and_load(self):
        result=self.install()
        self.assertEqual((result['status'],result['production_authorized']),('PASS',False))
        self.assertEqual(self.target.stat().st_mode&0o777,0o700)
        self.assertEqual({p.stat().st_mode&0o777 for p in self.target.iterdir()},{0o600})
        args=dict(trusted_operational_pin=self.pins['operational'],trusted_rehearsal_pin=self.pins['rehearsal'],owner=self.owner)
        self.assertEqual(load(self.target,**args),tool.public_of(self.keys['operational']))
        self.assertEqual(load_all(self.target,trusted_business_pin=self.pins['business'],**args),
                         {r:tool.public_of(k) for r,k in self.keys.items()})
        for pin in (self.pins['operational'],'0'*64,None):
            with self.assertRaises(ValueError):
                load_all(self.target,trusted_business_pin=pin,**args)

    def test_umask_does_not_widen(self):
        old=os.umask(0)
        try:
            self.install()
        finally:
            os.umask(old)
        self.assertEqual({p.stat().st_mode&0o777 for p in self.target.iterdir()},{0o600})

    def test_no_overwrite(self):
        self.install()
        before={p.name:p.read_bytes() for p in self.target.iterdir()}
        with self.assertRaises(FileExistsError):
            self.install()
        self.assertEqual({p.name:p.read_bytes() for p in self.target.iterdir()},before)

    def test_private_key_refused(self):
        pem=b'-----BEGIN ENCRYPTED PRIVATE KEY-----\n'
        for path in (self.source/'key.pem',self.root/'authorities'/'forgotten.txt',self.root/'authorities'/'x.nonces'):
            path.write_bytes(pem)
            with self.assertRaisesRegex(ValueError,'private key'):
                self.install()
            path.unlink()
        self.assertFalse(self.target.exists())

    def test_raw_seed_disguised_as_public_refused(self):
        (self.source/FILES['business'][0]).write_bytes(b's'*32)
        (self.source/FILES['business'][1]).write_bytes(hashlib.sha256(b's'*32).hexdigest().encode()+b'\n')
        with self.assertRaisesRegex(ValueError,'trusted pins'):
            self.install()

    def test_source_content(self):
        (self.source/'extra').write_bytes(b'')
        with self.assertRaisesRegex(ValueError,'exactly'):
            self.install()
        (self.source/'extra').unlink()
        path=self.source/FILES['business'][0]
        raw=path.read_bytes()
        path.unlink()
        path.symlink_to(self.root/'elsewhere')
        with self.assertRaises(OSError):
            self.install()
        path.unlink()
        path.write_bytes(raw+b'x')
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse(self.target.exists())

    def test_same_key_two_roles(self):
        pins=self.material(dict(self.keys,business=self.keys['rehearsal']))
        with self.assertRaises(ValueError):
            self.install(pins=pins)

    def test_unsafe_directories(self):
        for path in (self.root/'authorities',self.revocations):
            path.chmod(0o755)
            with self.assertRaises(ValueError):
                self.install()
            path.chmod(0o700)
        self.root.chmod(0o770)
        with self.assertRaisesRegex(ValueError,'ancestor'):
            self.install()
        self.root.chmod(0o700)
        link=self.root/'link'
        link.symlink_to(self.root/'authorities')
        with self.assertRaises(ValueError):
            self.install(link/'gen')

    def test_partial_generation_fails_closed(self):
        real,calls=provision.create,[]
        def crash(fd,name,value):
            if len(calls)==3:
                raise OSError('synthetic crash')
            calls.append(name)
            real(fd,name,value)
        with mock.patch.object(provision,'create',crash),self.assertRaises(OSError):
            self.install()
        with self.assertRaises(OSError):
            provision.status(self.target,self.revocations,self.pins,owner=self.owner)
        with self.assertRaises(FileExistsError):
            self.install()

    def test_status_detects_extra_file_permissions_and_tampering(self):
        self.install()
        args=(self.target,self.revocations,self.pins)
        path=self.target/FILES['business'][0]
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            provision.status(*args,owner=self.owner)
        path.chmod(0o600)
        raw=path.read_bytes()
        path.write_bytes(bytes(32))
        with self.assertRaises(ValueError):
            provision.status(*args,owner=self.owner)
        path.write_bytes(raw)
        self.assertEqual(provision.status(*args,owner=self.owner)['status'],'PASS')
        (self.target/'extra').write_bytes(b'')
        with self.assertRaises(ValueError):
            provision.status(*args,owner=self.owner)

    @unittest.skipIf(os.geteuid()==0,'requires an unprivileged user')
    def test_cli_requires_root(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            code=provision.main(['init-revocations','--directory',str(self.ledgers)])
        self.assertEqual((code,json.loads(out.getvalue())['error']),(1,'PermissionError'))
        self.assertEqual(list(self.ledgers.iterdir()),[])


class RevocationTests(Base):
    def test_revoked_pin_blocks_every_caller(self):
        self.install()
        self.assertEqual(self.review()['status'],'PASS')
        self.assertEqual(self.review(expected_head=self.head)['status'],'PASS')
        head=self.revoke()['revocation_head']
        result=self.review()
        self.assertEqual((result['status'],result['revoked_pins']),('BLOCKED',[self.pins['business']]))
        self.assertEqual(revocation.review(self.revocations,[self.pins['business']],self.owner)['status'],'BLOCKED')
        self.assertEqual(revocation.review(self.revocations,[self.pins['rehearsal']],self.owner,expected_head=head)['status'],'PASS')
        with self.assertRaises(ValueError):
            provision.status(self.target,self.revocations,self.pins,owner=self.owner)
        with self.assertRaises(ValueError):
            self.install(self.root/'authorities'/'gen-0002')

    def test_revoked_under_another_role_is_refused(self):
        self.revoke('rehearsal',self.pins['operational'])
        self.assertEqual(self.review()['status'],'BLOCKED')

    def test_append_only(self):
        path=self.revocations/revocation.NAME
        inode=path.stat().st_ino
        for role in FILES:
            before=path.read_bytes()
            self.revoke(role,reason='rotation')
            self.assertTrue(path.read_bytes().startswith(before))
        self.assertEqual(path.stat().st_ino,inode)
        with self.assertRaises(ValueError):
            self.revoke()
        with self.assertRaises(FileExistsError):
            provision.init_revocations(self.revocations,owner=self.owner)
        self.assertEqual(len(revocation.parse(path.read_bytes())),4)

    def test_every_alteration_blocks(self):
        other='e'*64
        for pin in (other,'f'*64):
            self.revoke('business',pin)
        path=self.revocations/revocation.NAME
        raw=path.read_bytes()
        self.assertEqual(self.review()['status'],'PASS')
        lines=raw.splitlines(keepends=True)
        changed=[b'',b'\n',raw[:-1],raw+b'\n',raw[:-20],lines[1]+lines[2],lines[0]+lines[2],
                 lines[0]+lines[2]+lines[1],raw+lines[2],raw.replace(other.encode(),b'd'*64),
                 raw.replace(b'compromise',b'rotation'),raw.replace(b'\n',b'\r\n'),b'null\n',b'['*100000+b'\n']
        for value in changed:
            path.write_bytes(value)
            self.assertEqual(self.review()['status'],'BLOCKED',value[:60])
            self.assertEqual(path.read_bytes(),value)
        for size in range(len(raw)):
            if raw[:size] not in (lines[0],lines[0]+lines[1]):
                with self.assertRaises(ValueError):
                    revocation.parse(raw[:size])
        path.unlink()
        self.assertEqual(self.review()['status'],'BLOCKED')

    def test_truncated_tail_needs_external_head(self):
        path=self.revocations/revocation.NAME
        before=path.read_bytes()
        head=self.revoke()['revocation_head']
        path.write_bytes(before)
        self.assertEqual(self.review()['status'],'PASS')
        self.assertEqual(self.review(expected_head=head)['status'],'BLOCKED')

    def test_permissions_owner_and_inputs(self):
        path=self.revocations/revocation.NAME
        for mode in (0o644,0o660,0o400):
            path.chmod(mode)
            self.assertEqual(self.review()['status'],'BLOCKED')
        path.chmod(0o600)
        self.revocations.chmod(0o750)
        self.assertEqual(self.review()['status'],'BLOCKED')
        self.revocations.chmod(0o700)
        self.assertEqual(revocation.review(self.revocations,self.pins,self.owner+1)['status'],'BLOCKED')
        for pins in ({},[],'a'*64,None,['a'*63],['A'*64],['a'*64]*2,{'other':'a'*64},[1],['a'*64+'\n']):
            self.assertEqual(revocation.review(self.revocations,pins,self.owner)['status'],'BLOCKED')
        for directory in ('relative',None,self.root/'absent'):
            self.assertEqual(revocation.review(directory,self.pins,self.owner)['status'],'BLOCKED')
        os.link(path,self.root/'hardlink')
        self.assertEqual(self.review()['status'],'BLOCKED')

    def test_bad_revocation_arguments_leave_list_unchanged(self):
        path=self.revocations/revocation.NAME
        before=path.read_bytes()
        for role,pin,reason in (('other','a'*64,'loss'),('business','a'*63,'loss'),('business','a'*64,'x')):
            with self.assertRaises(ValueError):
                provision.revoke(self.revocations,role,pin,reason,owner=self.owner)
        self.assertEqual(path.read_bytes(),before)


class LedgerTests(Base):
    def init(self,kind):
        return provision.init_ledger(kind,self.ledgers,self.revocations,owner=self.owner)

    def test_once_and_never_again(self):
        for kind,module in provision.LEDGERS.items():
            path=self.ledgers/module.FILENAME
            self.init(kind)
            before=path.read_bytes()
            with self.assertRaises(FileExistsError):
                self.init(kind)
            self.assertEqual(path.read_bytes(),before)
            path.unlink()
            with self.assertRaises(FileExistsError):
                self.init(kind)
            self.assertFalse(path.exists())

    def test_existing_ledger_without_marker_untouched(self):
        path=self.ledgers/rec_operational_ledger.FILENAME
        rec_operational_ledger.initialize(path)
        before=path.read_bytes()
        with self.assertRaises(FileExistsError):
            self.init('operational')
        self.assertEqual(path.read_bytes(),before)
        self.assertFalse((self.revocations/'ledger-operational.initialized').exists())

    def test_rehearsal_ledger_in_service_elsewhere_is_never_replaced(self):
        from unittest.mock import patch
        import rec_operational_orchestrator as orchestrator
        self.assertEqual(orchestrator.Paths().rehearsal_ledger,provision.REHEARSAL_LEDGER)
        live=self.root/'in-service.sqlite3'
        live.write_bytes(b'kept')
        with patch.object(provision,'REHEARSAL_LEDGER',live):
            with self.assertRaises(FileExistsError):
                self.init('rehearsal')
            self.init('operational')
        self.assertEqual(live.read_bytes(),b'kept')
        self.assertEqual([p.name for p in self.ledgers.iterdir()],[rec_operational_ledger.FILENAME])
        self.assertFalse((self.revocations/'ledger-rehearsal.initialized').exists())

    def test_requires_revocation_list(self):
        (self.revocations/revocation.NAME).unlink()
        with self.assertRaises(OSError):
            self.init('operational')
        self.assertEqual(list(self.ledgers.iterdir()),[])

    def envelope(self,kind):
        body=tool.validate(kind,{n:('sha256:' if p.startswith('sha') else '')+
            ('b' if n=='target' else 'a')*int(p.split('{')[1][:-1]) for n,p in tool.TYPES[kind][2].items() if n!='nonce'})
        import base64
        payload=tool.payload_of(kind,body,10,datetime.now(timezone.utc))
        signature=self.keys[tool.TYPES[kind][0]].sign(tool.canonical(payload))
        return dict(payload=payload,signature=base64.b64encode(signature).decode()),body

    def test_provision_sign_consume_then_rotate(self):
        self.install()
        for kind in provision.LEDGERS:
            self.init(kind)
        public=load_all(self.target,trusted_rehearsal_pin=self.pins['rehearsal'],
            trusted_operational_pin=self.pins['operational'],trusted_business_pin=self.pins['business'],owner=self.owner)
        ledger=self.ledgers/rec_approval_replay.FILENAME
        envelope,body=self.envelope('rehearsal')
        args=(ledger,envelope,public['rehearsal'])
        self.assertEqual(rec_approval_replay.consume(*args,approved_pin=self.pins['rehearsal'],expected=body)['status'],'PASS')
        self.assertEqual(rec_approval_replay.consume(*args,approved_pin=self.pins['rehearsal'],expected=body)['status'],'FAIL')
        ledger=self.ledgers/rec_operational_ledger.FILENAME
        envelope,body=self.envelope('operational')
        def consume(pins,key):
            return rec_operational_consumption.consume(ledger,envelope,key,approved_pin=pins['operational'],
                                                       rehearsal_pin=pins['rehearsal'],expected=body)['status']
        self.assertEqual(consume(self.pins,public['operational']),'PASS')
        before=ledger.read_bytes()
        old=dict(self.pins)
        self.revoke('operational',reason='rotation')
        self.keys['operational']=Ed25519PrivateKey.generate()
        self.pins=self.material(self.keys)
        self.assertEqual(self.install(self.target.with_name('gen-0002'))['status'],'PASS')
        self.assertEqual(revocation.review(self.revocations,old,self.owner)['status'],'BLOCKED')
        self.assertEqual(self.review()['status'],'PASS')
        self.assertEqual(consume(old,public['operational']),'FAIL')
        self.assertEqual(consume(self.pins,tool.public_of(self.keys['operational'])),'FAIL')
        with self.assertRaises(FileExistsError):
            self.init('operational')
        self.assertEqual(ledger.read_bytes(),before)
        with closing(sqlite3.connect(ledger)) as db:
            self.assertEqual(db.execute('SELECT nonce FROM rec_operational_consumed').fetchall(),[(body['nonce'],)])


if __name__=='__main__':
    unittest.main()
