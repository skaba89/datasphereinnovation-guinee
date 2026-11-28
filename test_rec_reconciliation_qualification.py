"""Synthetic reconciliation policy qualification using real SQLite and handler.

The fixture supplies named actors explicitly; authentication/MFA are outside
this scenario. No bank connector, real movement or external service is used.
"""
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing,contextmanager
from datetime import date

import server
import reconciliation


class Handler:
    def __init__(self,actor,role,payload=None):
        self.actor_id=actor
        self.actor=actor or 'bootstrap'
        self.role=role
        self.path='/api/admin/billing/reconciliation'
        raw=json.dumps(payload or {}).encode()
        from email.message import Message
        self.headers=Message()
        self.headers['Content-Length']=str(len(raw))
        self.headers['Content-Type']='application/json'
        self.rfile=io.BytesIO(raw)
        self.result=None

    def admin_authorized(self):
        return True

    def json_response(self,status,body):
        self.result=(status,body)


class ReconciliationQualificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'synthetic.sqlite3'
        self.today=date.today().isoformat()
        with self.connect() as db:
            import crm
            fields=crm.validate(dict(company='Synthetic',contact='Synthetic',email='probe@example.invalid',
                title='Synthetic opportunity',mode='CONSEIL',skills='',consultant_id='',
                next_action='',followup='',notes='',status='GAGNE'))
            db.execute('INSERT INTO opportunities(id,'+','.join(fields)+') VALUES('+','.join('?' for _ in range(len(fields)+1))+')',
                       ('opportunity',*fields.values()))
            db.execute("INSERT INTO organizations(id,name,name_key,kind,country,notes) VALUES('partner','Synthetic partner','synthetic partner','PARTENAIRE','','')")
            db.execute('INSERT INTO partner_agreements VALUES(?,?,?,?,?,?,?,?)',
                       ('agreement','partner','AGREEMENT','APPORT',self.today,self.today,'10','fixture'))
            db.execute('INSERT INTO partner_referrals VALUES(?,?,?,?,?,?,?)',
                       ('opportunity','agreement','EUR','1000','100','fixture',self.today))
            db.execute('INSERT INTO partner_commission_approvals VALUES(?,?,?,?,?)',
                       ('opportunity','100','APPROVAL',self.today,'fixture'))
            db.execute('INSERT INTO partner_commission_payments VALUES(?,?,?,?,?,?)',
                       ('commission','opportunity','SYNTHETIC-REF','100',self.today,'fixture'))
            db.execute('INSERT INTO expenses(id,reference,currency,amount,paid_date,category,description,mission_id,actor) VALUES(?,?,?,?,?,?,?,?,?)',
                       ('expense','SYNTHETIC-REF','EUR','120',self.today,'AUTRE','Synthetic expense','','fixture'))

    @contextmanager
    def connect(self):
        with closing(server.connect(self.path)) as db:
            with db:
                yield db

    def call(self,actor,role,payload=None,expected=200):
        h=Handler(actor,role,payload)
        reconciliation.handle(h,self.connect,'GET' if payload is None else 'POST')
        self.assertEqual(h.result[0],expected)
        return h.result[1]

    def proposal(self):
        item=self.call('finance','COMPTABLE')['items'][0]
        return dict(reference=item['reference'],fingerprint=item['fingerprint'],
                    treatment='DISTINCTS',reason='Synthetic distinct movements',evidence='Synthetic evidence')

    def movements(self):
        with self.connect() as db:
            return (db.execute('SELECT * FROM partner_commission_payments').fetchall(),
                    db.execute('SELECT * FROM expenses').fetchall())

    def test_four_eyes_and_immutable_movements(self):
        before=self.movements()
        proposal=self.proposal()
        rid=self.call('finance','COMPTABLE',proposal,201)['id']
        self.call('finance','COMPTABLE',proposal,409)
        decision=dict(request_id=rid,decision='APPROUVE',reason='Synthetic review')
        self.call('finance','COMPTABLE',decision,403)
        self.call('finance','ADMIN',decision,409)
        self.call('reviewer','ADMIN',decision,201)
        self.call('reviewer','ADMIN',decision,409)
        item=self.call('reviewer','ADMIN')['items'][0]
        self.assertEqual(item['treatment'],'DISTINCTS')
        self.assertEqual(self.movements(),before)
        with self.connect() as db:
            self.assertEqual(db.execute('SELECT event FROM billing_events ORDER BY id').fetchall(),
                [('RAPPROCHEMENT_PROPOSE',),('RAPPROCHEMENT_APPROUVE',)])

    def test_bootstrap_and_wrong_duplicate_refused(self):
        proposal=self.proposal()
        self.call(None,'ADMIN',proposal,403)
        self.call('finance','COMPTABLE',dict(proposal,treatment='DOUBLON'),409)
        self.call('finance','COMPTABLE',dict(proposal,fingerprint='0'*64),409)

    def test_changed_movement_invalidates_pending_decision(self):
        rid=self.call('finance','COMPTABLE',self.proposal(),201)['id']
        with self.connect() as db:
            db.execute("UPDATE expenses SET amount='130' WHERE id='expense'")
        self.call('reviewer','ADMIN',dict(request_id=rid,decision='APPROUVE',reason='Synthetic review'),409)
        with self.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM reconciliation_decisions').fetchone(),(0,))


if __name__=='__main__':
    unittest.main()
