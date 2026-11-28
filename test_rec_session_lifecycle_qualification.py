"""Deterministic session lifecycle regression checks on private SQLite."""
import unittest
from unittest.mock import patch
import accounts
import authentication as auth
import test_rec_named_auth_qualification as fixtures


class SessionLifecycleQualificationTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.NamedAuthQualificationTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def sessions(self):
        secret,_=self.f.enroll()
        self.f.now+=30
        first=self.f.token(self.f.login(otp=auth.totp(secret,self.f.now//30)))
        self.f.now+=30
        second=self.f.token(self.f.login(otp=auth.totp(secret,self.f.now//30)))
        return secret,first,second

    def test_password_change_revokes_all_sessions(self):
        secret,first,second=self.sessions()
        new='Synthetic-new-password-456!'
        self.f.now+=30
        payload=dict(password=self.f.password,new_password=new,otp=auth.totp(secret,self.f.now//30))
        with self.f.connect() as db:
            old=db.execute('SELECT salt,verifier FROM credentials').fetchone()
        self.f.action('change-password',payload,token=second)
        self.assertFalse(self.f.permission(first)[0])
        self.assertFalse(self.f.permission(second)[0])
        with self.f.connect() as db:
            salt,verifier=db.execute('SELECT salt,verifier FROM credentials').fetchone()
            self.assertNotEqual(salt,old[0])
            self.assertEqual(verifier,auth.derive(new,salt))
            self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone(),(0,))
        self.f.now+=30
        code=auth.totp(secret,self.f.now//30)
        self.f.login(401,otp=code)
        h=self.f.action('login',dict(username='synthetic.admin',password=new,otp=code))
        self.assertTrue(self.f.permission(self.f.token(h))[0])

    def test_password_change_rejects_replayed_mfa(self):
        secret,first,second=self.sessions()
        self.f.action('change-password',dict(password=self.f.password,
            new_password='Synthetic-new-password-456!',otp=auth.totp(secret,self.f.now//30)),
            401,token=second)
        self.assertTrue(self.f.permission(first)[0])
        self.assertTrue(self.f.permission(second)[0])

    def test_selective_revocation_preserves_current_and_other_account(self):
        _,first,second=self.sessions()
        other='dsig_'+'b'*43
        with self.f.connect() as db:
            db.execute('INSERT INTO accounts(id,username,role,key_hash) VALUES(?,?,?,?)',
                ('other','synthetic.other','COMMERCIAL',accounts.digest('synthetic-other-key')))
            db.execute('INSERT INTO sessions VALUES(?,?,?)',(accounts.digest(other),'other',self.f.now+1800))
        self.f.action('revoke-others',{'password':'Wrong-password-123!'},401,token=second)
        self.assertTrue(self.f.permission(first)[0])
        h=self.f.action('revoke-others',{'password':self.f.password},token=second)
        self.assertEqual(h.result[1],{'revoked':1})
        self.assertFalse(self.f.permission(first)[0])
        self.assertTrue(self.f.permission(second)[0])
        self.assertTrue(self.f.permission(other,'/api/admin/crm')[0])

    def test_rate_limit_and_expiration(self):
        # Isolate wall-clock independent limiter without expensive password work.
        payload=dict(username='synthetic.admin',password='short')
        with patch.object(auth.time,'monotonic',return_value=1000):
            for _ in range(10):
                self.f.action('login',payload,400)
            self.f.action('login',payload,429)
        with patch.object(auth.time,'monotonic',return_value=1061):
            self.f.action('login',payload,400)
