"""SaaS portal isolation using real projections and synthetic named sessions."""
import unittest
from datetime import date,timedelta
from decimal import Decimal
import client_portal
import test_rec_object_isolation as fixtures
import accounts
import test_rec_named_auth_qualification as auth_fixtures


class SaaSIsolationTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.ObjectIsolationTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        today=date.today().isoformat()
        end=(date.today()+timedelta(days=30)).isoformat()
        with self.f.f.connect() as db:
            for suffix in ('a','b'):
                offer='offer-'+suffix
                sub='subscription-'+suffix
                db.execute('INSERT INTO saas_offers(id,opportunity_id,title,valid_until,inputs,estimate,actor) VALUES(?,?,?,?,?,?,?)',
                    (offer,'opp-'+suffix,'SaaS '+suffix,end,'{}','{}','internal-actor-'+suffix))
                db.execute('INSERT INTO saas_subscriptions(id,offer_id,starts_on,ends_on,reference,actor) VALUES(?,?,?,?,?,?)',
                    (sub,offer,today,end,sub,'internal-actor-'+suffix))
                db.execute('INSERT INTO saas_billing_preparations(subscription_id,period_start,period_end,currency,recurring,one_off,actor) VALUES(?,?,?,?,?,?,?)',
                    (sub,today,end,'EUR','100','20','internal-actor-'+suffix))
                iid=db.execute('INSERT INTO saas_invoice_register(subscription_id,period_start,reference,issued_on,due_on,tax,actor) VALUES(?,?,?,?,?,?,?)',
                    (sub,today,'saas-invoice-'+suffix,today,end,'24','internal-actor-'+suffix)).lastrowid
                db.execute('INSERT INTO saas_receipts(id,invoice_id,reference,amount,paid_on,actor) VALUES(?,?,?,?,?,?)',
                    ('receipt-'+suffix,iid,'saas-payment-'+suffix,'50' if suffix=='a' else '80',today,'internal-actor-'+suffix))
            db.execute('INSERT INTO saas_subscription_events(subscription_id,version,action,evidence,actor,effective_on,previous_end) VALUES(?,?,?,?,?,?,?)',
                ('subscription-a',1,'SUSPENSION','internal evidence','internal-actor-a',today,end))

    def portal(self,suffix,query,expected=200):
        return self.f.call('CLIENT-'+suffix,client_portal,query=query,expected=expected)

    def test_subscription_projection_and_lifecycle(self):
        for suffix in ('a','b'):
            result=self.portal(suffix,'?kind=subscriptions')
            self.assertEqual(result['total'],1)
            item=result['items'][0]
            self.assertEqual(item['reference'],'subscription-'+suffix)
            self.assertEqual(item['lifecycle'],'SUSPENSION' if suffix=='a' else 'NORMAL')
            self.assertEqual(set(item),{'reference','title','starts_on','ends_on','status','lifecycle'})

    def test_invoice_receipts_and_balances_isolated(self):
        for suffix in ('a','b'):
            result=self.portal(suffix,'?kind=invoices')
            self.assertEqual(result['total'],2)
            rows={r['kind']:r for r in result['items']}
            self.assertEqual(rows['PRESTATION']['reference'],'invoice-'+suffix)
            item=rows['SAAS']
            self.assertEqual(item['reference'],'saas-invoice-'+suffix)
            self.assertEqual(Decimal(item['amount']),Decimal('144'))
            paid=Decimal('50' if suffix=='a' else '80')
            self.assertEqual(Decimal(item['paid']),paid)
            self.assertEqual(Decimal(item['balance']),Decimal('144')-paid)
            self.assertEqual([r['reference'] for r in item['payments']],['saas-payment-'+suffix])
            self.assertEqual(set(item['payments'][0]),{'reference','amount','paid_on'})
            self.assertNotIn('id',item)
            self.assertNotIn('actor',item)

    def test_search_and_query_cannot_escape_scope(self):
        self.assertEqual(self.portal('a','?kind=subscriptions&q=subscription-b')['total'],0)
        self.assertEqual(self.portal('a','?kind=invoices&q=saas-payment-b')['total'],0)
        self.portal('a','?kind=subscriptions&organization_id=org-b',400)
        self.portal('a','?kind=invoices&kind=subscriptions',400)

    def test_session_revoked_between_authorization_and_projection(self):
        token=self.f.tokens['CLIENT-a']
        h=auth_fixtures.Handler('/api/admin/client-portal?kind=subscriptions',token=token,method='GET')
        def authorize_then_revoke():
            allowed=accounts.authorize(h,self.f.f.connect,'')
            self.assertTrue(allowed)
            with self.f.f.connect() as db:
                db.execute('DELETE FROM sessions WHERE token_hash=?',(accounts.digest(token),))
            return allowed
        h.admin_authorized=authorize_then_revoke
        client_portal.handle(h,self.f.f.connect,'GET')
        self.assertEqual(h.result[0],403)
        self.assertNotIn('items',h.result[1])
