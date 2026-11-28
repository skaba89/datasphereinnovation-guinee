"""Named authentication qualification on a private synthetic SQLite database.

Real application authentication and RBAC functions; no production credentials.
Fixed clock makes TOTP window/replay checks deterministic.
"""
import io
import json
import os
import tempfile
import unittest
from contextlib import closing,contextmanager
from email.message import Message
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet

import accounts
import authentication as auth
import server


class Handler:
    def __init__(self,path,payload=None,token=None,method='POST'):
        self.path=path
        self.command=method
        self.client_address=('127.0.0.1',12345)
        self.headers=Message()
        self.headers['Origin']='https://qualification.invalid'
        self.headers['X-DSIG-Session']='cookie'
        if token:
            self.headers['Authorization']='Bearer session'
            self.headers['Cookie']='dsig_session='+token
        raw=json.dumps(payload or {}).encode()
        self.headers['Content-Type']='application/json'
        self.headers['Content-Length']=str(len(raw))
        self.rfile=io.BytesIO(raw)
        self.result=None
        self.session_cookie_header=None

    def expected_origin(self):
        return 'https://qualification.invalid'

    def secure_cookie(self):
        return True

    def json_response(self,status,body):
        self.result=(status,body)


class NamedAuthQualificationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'synthetic.sqlite3'
        self.env=patch.dict(os.environ,{'DSIG_ENV':'REC','DSIG_MFA_KEY':Fernet.generate_key().decode(),
            'DSIG_MFA_REQUIRED_ROLES':'DIRECTION,CONTROLE,COMPTABLE,AUDITEUR'})
        self.env.start()
        self.addCleanup(self.env.stop)
        limiter=patch.object(auth,'ATTEMPTS',{})
        limiter.start()
        self.addCleanup(limiter.stop)
        self.now=1800000000
        clock=patch.object(auth.time,'time',side_effect=lambda:self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.password='Synthetic-password-123!'
        self.key='dsig_'+'a'*43
        with self.connect() as db:
            db.execute('INSERT INTO accounts(id,username,role,key_hash) VALUES(?,?,?,?)',
                ('synthetic-admin','synthetic.admin','ADMIN',accounts.digest(self.key)))

    @contextmanager
    def connect(self):
        with closing(server.connect(self.db)) as db:
            with db:
                yield db

    def action(self,action,payload,expected=200,token=None):
        h=Handler('/api/auth/'+action,payload,token)
        auth.handle(h,self.connect)
        self.assertEqual(h.result[0],expected)
        return h

    def activate(self):
        payload=dict(username='synthetic.admin',password=self.password,key=self.key)
        self.action('activate',payload)
        return payload

    def login(self,expected=200,**extra):
        return self.action('login',dict(username='synthetic.admin',password=self.password,**extra),expected)

    def token(self,h):
        cookie=h.session_cookie_header
        self.assertIn('HttpOnly',cookie)
        self.assertIn('SameSite=Strict',cookie)
        self.assertIn('Secure',cookie)
        self.assertNotIn('token',h.result[1])
        return cookie.split(';',1)[0].split('=',1)[1]

    def permission(self,token,path='/api/admin/billing',method='GET'):
        h=Handler(path,token=token,method=method)
        allowed=accounts.authorize(h,self.connect,'')
        return allowed,h

    def enroll(self):
        self.activate()
        token=self.token(self.login())
        allowed,h=self.permission(token)
        self.assertFalse(allowed)
        self.assertEqual(h.result[0],403)
        secret=self.action('mfa-setup',{'password':self.password},token=token).result[1]['secret']
        confirmed=self.action('mfa-confirm',{'code':auth.totp(secret,self.now//30)},token=token)
        self.assertFalse(self.permission(token)[0])
        return secret,confirmed.result[1]['recovery_codes']

    def test_activation_single_use_and_password_hash(self):
        payload=self.activate()
        self.action('activate',payload,401)
        with self.connect() as db:
            salt,verifier=db.execute('SELECT salt,verifier FROM credentials').fetchone()
            self.assertEqual(verifier,auth.derive(self.password,salt))
            self.assertNotEqual(verifier,self.password)
        self.action('login',dict(username='synthetic.admin',password='Wrong-password-123!'),401)
        self.assertTrue(self.login().result[1]['mfa_required'])

    def test_mfa_replay_and_encrypted_secret(self):
        secret,_=self.enroll()
        self.now+=30
        code=auth.totp(secret,self.now//30)
        token=self.token(self.login(otp=code))
        self.assertTrue(self.permission(token)[0])
        self.login(401,otp=code)
        with self.connect() as db:
            encrypted,enabled=db.execute('SELECT secret,enabled FROM mfa').fetchone()
            self.assertTrue(encrypted.startswith('fernet:'))
            self.assertNotIn(secret,encrypted)
            self.assertEqual(auth.decrypt_secret(encrypted),secret)
            self.assertEqual(enabled,1)

    def test_recovery_single_use_and_session_revocation(self):
        secret,codes=self.enroll()
        self.now+=30
        first=self.token(self.login(otp=auth.totp(secret,self.now//30)))
        second=self.token(self.login(otp=codes[0]))
        self.assertFalse(self.permission(first)[0])
        self.assertTrue(self.permission(second)[0])
        self.login(401,otp=codes[0])
        self.action('logout',{},token=second)
        self.assertFalse(self.permission(second)[0])

    def test_rbac_and_expiration(self):
        secret,_=self.enroll()
        self.now+=30
        token=self.token(self.login(otp=auth.totp(secret,self.now//30)))
        self.assertTrue(self.permission(token)[0])
        self.assertFalse(self.permission(token,'/api/admin/client-portal')[0])
        self.now+=auth.TTL+1
        self.assertFalse(self.permission(token)[0])
        self.assertTrue(accounts.allowed('COMPTABLE','billing','POST'))
        self.assertFalse(accounts.allowed('COMPTABLE','accounts','POST'))
        self.assertTrue(accounts.allowed('AUDITEUR','audit','GET'))
        self.assertFalse(accounts.allowed('AUDITEUR','audit','POST'))
