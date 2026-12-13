"""Independent expected RBAC matrix, exercised against actual named sessions.

Synthetic session fixtures bypass login only; the real authorization function
and SQLite audit records are exercised. No real accounts or external calls.
"""
import secrets
import unittest
import accounts
import test_rec_named_auth_qualification as fixtures

RESOURCES=set('requests crm quotes tenders consultants missions billing direction accounts audit documents alerts notifications my-activity recruitment client-portal'.split())
EXPECTED={
    'ADMIN':(RESOURCES-{'my-activity','client-portal'},RESOURCES-{'my-activity','client-portal'}),
    'DIRECTION':(set('direction billing missions quotes crm tenders alerts notifications'.split()),{'notifications'}),
    'COMMERCIAL':(set('requests crm quotes tenders consultants notifications'.split()),set('requests crm quotes tenders notifications'.split())),
    'RH':(set('consultants requests recruitment'.split()),{'consultants','recruitment'}),
    'PROJET':({'missions','consultants','quotes','notifications'},{'missions','notifications'}),
    'CONTROLE':({'direction','missions','billing','quotes'},set()),
    'COMPTABLE':({'billing','missions','notifications'},{'billing','notifications'}),
    'AUDITEUR':({'direction','audit'},set()),
    'CONSULTANT':({'my-activity'},{'my-activity'}),
    'CLIENT':({'client-portal'},{'client-portal'}),
}
REQUIRED={'ADMIN','CLIENT','DIRECTION','CONTROLE','COMPTABLE','AUDITEUR'}


class RBACMatrixQualificationTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.NamedAuthQualificationTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.tokens={}
        with self.f.connect() as db:
            for role in EXPECTED:
                oid='matrix-'+role
                token='dsig_'+secrets.token_urlsafe(32)
                self.tokens[role]=token
                db.execute('INSERT INTO accounts(id,username,role,key_hash) VALUES(?,?,?,?)',
                    (oid,oid,role,accounts.digest(secrets.token_urlsafe(32))))
                db.execute('INSERT INTO sessions VALUES(?,?,?)',
                    (accounts.digest(token),oid,self.f.now+1800))
                if role in REQUIRED:
                    db.execute('INSERT INTO mfa(account_id,secret,enabled) VALUES(?,?,1)',
                        (oid,'synthetic-enrolled-fixture'))

    def test_complete_policy_matrix(self):
        self.assertEqual(set(accounts.ROLES),set(EXPECTED))
        self.assertEqual(set(accounts.RESOURCES),RESOURCES)
        for role,(read,write) in EXPECTED.items():
            for resource in sorted(RESOURCES):
                for method in ('GET','POST','PATCH','DELETE'):
                    with self.subTest(role=role,resource=resource,method=method):
                        expected=resource in (read if method=='GET' else write)
                        self.assertEqual(accounts.allowed(role,resource,method),expected)

    def test_complete_named_session_matrix(self):
        accepted=denied=0
        for role,(read,write) in EXPECTED.items():
            for resource in sorted(RESOURCES):
                for method in ('GET','POST','PATCH','DELETE'):
                    with self.subTest(role=role,resource=resource,method=method):
                        expected=resource in (read if method=='GET' else write)
                        allowed,h=self.f.permission(self.tokens[role],'/api/admin/'+resource,method)
                        self.assertEqual(allowed,expected)
                        self.assertEqual(h.role,role)
                        if expected:
                            accepted+=1
                        else:
                            denied+=1
                            self.assertEqual(h.result[0],403)
        with self.f.connect() as db:
            counts=dict(db.execute("SELECT action,count(*) FROM access_events GROUP BY action"))
        self.assertEqual(counts,{'AUTORISE':accepted,'REFUSE':denied})
        self.assertEqual(accepted+denied,640)

    def test_unknown_role_resource_method_denied(self):
        self.assertFalse(accounts.allowed('UNKNOWN','billing','GET'))
        self.assertFalse(accounts.allowed('ADMIN','unknown','GET'))
        self.assertFalse(accounts.allowed('ADMIN','billing','PUT'))
        allowed,h=self.f.permission(self.tokens['ADMIN'],'/api/admin/unknown')
        self.assertFalse(allowed)
        self.assertEqual(h.result[0],403)

    def test_required_mfa_gate_for_all_six_roles(self):
        self.assertEqual({r for r in EXPECTED if accounts.mfa_required(r)},REQUIRED)
        with self.f.connect() as db:
            db.execute('UPDATE mfa SET enabled=0')
        for role in REQUIRED:
            with self.subTest(role=role):
                resource=next(iter(sorted(EXPECTED[role][0])))
                allowed,h=self.f.permission(self.tokens[role],'/api/admin/'+resource)
                self.assertFalse(allowed)
                self.assertEqual(h.result[0],403)
                self.assertEqual(accounts.effective_permissions(role,False),{})
        with self.f.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM access_events WHERE action='MFA_REQUISE'").fetchone(),(6,))

    def test_disabled_account_and_expired_session(self):
        with self.f.connect() as db:
            db.execute("UPDATE accounts SET enabled=0 WHERE id='matrix-COMMERCIAL'")
        allowed,h=self.f.permission(self.tokens['COMMERCIAL'],'/api/admin/crm')
        self.assertFalse(allowed)
        self.assertEqual(h.result[0],401)
        self.f.now+=1801
        allowed,h=self.f.permission(self.tokens['ADMIN'])
        self.assertFalse(allowed)
        self.assertEqual(h.result[0],401)

    def test_cross_site_and_missing_origin_refused(self):
        for method in ('GET','POST'):
            h=fixtures.Handler('/api/admin/billing',token=self.tokens['ADMIN'],method=method)
            h.headers['Sec-Fetch-Site']='cross-site'
            self.assertFalse(accounts.authorize(h,self.f.connect,''))
            self.assertEqual(h.result[0],403)
        h=fixtures.Handler('/api/admin/billing',token=self.tokens['ADMIN'],method='POST')
        del h.headers['Origin']
        self.assertFalse(accounts.authorize(h,self.f.connect,''))
        self.assertEqual(h.result[0],403)
