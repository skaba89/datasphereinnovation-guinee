"""Object-level isolation with real handlers and synthetic named sessions."""
import secrets
import unittest
from datetime import date
import accounts
import crm
import client_portal
import own_activity
import test_rec_named_auth_qualification as fixtures


class ObjectIsolationTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.NamedAuthQualificationTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.tokens={}
        self.today=date.today().isoformat()
        with self.f.connect() as db:
            for suffix in ('a','b'):
                org='org-'+suffix
                opp='opp-'+suffix
                quote='quote-'+suffix
                consultant='consultant-'+suffix
                mission='mission-'+suffix
                db.execute("INSERT INTO organizations(id,name,name_key,kind,country,notes) VALUES(?,?,?,'CLIENT','','')",(org,org,org))
                fields=crm.validate(dict(company=org,contact='Synthetic',email='',title=opp,
                    mode='REGIE',skills='',consultant_id='',next_action='',followup='',notes='',status='GAGNE'))
                db.execute('INSERT INTO opportunities(id,'+','.join(fields)+') VALUES('+','.join('?' for _ in range(len(fields)+1))+')',(opp,*fields.values()))
                db.execute('INSERT INTO organization_links VALUES(?,?)',(opp,org))
                db.execute("INSERT INTO quotes(id,opportunity_id,title,scope,mode,currency,days,rate,daily_cost,expenses,fixed_price,status) VALUES(?,?,?,'Synthetic','REGIE','EUR','1','500','300','0','0','ACCEPTE')",(quote,opp,quote))
                db.execute("INSERT INTO consultants(id,name,email,role,skills,location,experience,availability,notes,status) VALUES(?,?,?,'Data','SQL','','','','','DISPONIBLE')",(consultant,consultant,suffix+'@example.invalid'))
                db.execute('INSERT INTO missions(id,quote_id,opportunity_id,consultant_id,contract_ref,start_date,end_date) VALUES(?,?,?,?,?,?,?)',(mission,quote,opp,consultant,'contract-'+suffix,self.today,self.today))
                db.execute('INSERT INTO invoices(id,mission_id,reference,amount,due_date) VALUES(?,?,?,?,?)',('invoice-'+suffix,mission,'invoice-'+suffix,'500',self.today))
                for role in ('CLIENT','CONSULTANT'):
                    aid=role+'-'+suffix
                    token='dsig_'+secrets.token_urlsafe(32)
                    self.tokens[aid]=token
                    db.execute('INSERT INTO accounts(id,username,role,key_hash,consultant_id) VALUES(?,?,?,?,?)',(aid,aid,role,accounts.digest(secrets.token_urlsafe(32)),consultant if role=='CONSULTANT' else ''))
                    db.execute('INSERT INTO sessions VALUES(?,?,?)',(accounts.digest(token),aid,self.f.now+1800))
                    if role=='CLIENT':
                        db.execute('INSERT INTO credentials VALUES(?,?,?)',(aid,'synthetic','synthetic'))
                        db.execute('INSERT INTO mfa(account_id,secret,enabled) VALUES(?,?,1)',(aid,'synthetic'))
                        db.execute('INSERT INTO client_accounts VALUES(?,?)',(aid,org))

    def call(self,actor,module,method='GET',payload=None,query='',expected=200):
        resource='client-portal' if module is client_portal else 'my-activity'
        h=fixtures.Handler('/api/admin/'+resource+query,payload,self.tokens[actor],method)
        h.admin_authorized=lambda: accounts.authorize(h,self.f.connect,'')
        module.handle(h,self.f.connect,method)
        self.assertEqual(h.result[0],expected)
        return h.result[1]

    def test_clients_contracts_invoices_isolated(self):
        for suffix in ('a','b'):
            for kind,prefix in [('contracts','contract-'),('invoices','invoice-')]:
                result=self.call('CLIENT-'+suffix,client_portal,query='?kind='+kind)
                self.assertEqual(result['organization'],'org-'+suffix)
                self.assertEqual([r['reference'] for r in result['items']],[prefix+suffix])
        self.call('CLIENT-a',client_portal,query='?organization_id=org-b',expected=400)

    def test_ticket_cannot_override_organization(self):
        data=dict(title='Synthetic support',description='Synthetic text')
        self.call('CLIENT-a',client_portal,'POST',dict(data,organization_id='org-b'),expected=400)
        ticket=self.call('CLIENT-a',client_portal,'POST',data,expected=201)['id']
        self.assertEqual([r['id'] for r in self.call('CLIENT-a',client_portal,query='?kind=tickets')['items']],[ticket])
        self.assertEqual(self.call('CLIENT-b',client_portal,query='?kind=tickets')['items'],[])

    def test_consultant_read_write_isolation(self):
        result=self.call('CONSULTANT-a',own_activity)
        self.assertEqual([r['id'] for r in result['missions']],['mission-a'])
        self.assertNotIn('rate',result['missions'][0])
        self.assertNotIn('daily_cost',result['missions'][0])
        activity=dict(mission_id='mission-b',work_date=self.today,worked='1',billable='1',expenses='0',description='Synthetic')
        self.call('CONSULTANT-a',own_activity,'POST',activity,expected=403)
        self.call('CONSULTANT-a',own_activity,'POST',dict(activity,mission_id='mission-a'),expected=201)
        self.assertEqual(self.call('CONSULTANT-b',own_activity)['items'],[])
        with self.f.connect() as db:
            self.assertEqual(db.execute('SELECT mission_id,consultant_id FROM activity').fetchall(),[('mission-a','consultant-a')])

    def test_cross_role_and_revoked_binding(self):
        self.call('CLIENT-a',own_activity,expected=403)
        self.call('CONSULTANT-a',client_portal,expected=403)
        with self.f.connect() as db:
            db.execute("DELETE FROM client_accounts WHERE account_id='CLIENT-a'")
        self.call('CLIENT-a',client_portal,expected=403)
