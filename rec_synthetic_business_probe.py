"""Fixed synthetic intake/CRM scenario for the isolated application probe.

No external mail delivery, no live credentials, no existing database.
"""
import json
import re
from datetime import date,timedelta
from urllib.error import HTTPError
from urllib.request import Request


def exercise(opener,base,token,conn_factory):
    def call(path,method='GET',payload=None,authorized=False,expected=200):
        headers={}
        if authorized:
            headers['Authorization']='Bearer '+token
        data=None
        if payload is not None:
            data=json.dumps(payload).encode()
            headers['Content-Type']='application/json'
        request=Request(base+path,data=data,headers=headers,method=method)
        try:
            response=opener.open(request,timeout=3)
        except HTTPError as exc:
            response=exc
        with response:
            if response.status!=expected:
                raise ValueError('business HTTP status rejected')
            return json.loads(response.read(65536))
    payload=dict(nom='Synthetic contact',org='Synthetic organization',
                 email='probe@example.invalid',besoin='Demande de devis',
                 message='Synthetic rehearsal only',consent=True)
    call('/api/admin/requests',expected=401)
    call('/api/requests','POST',dict(payload,consent=False),expected=400)
    first=call('/api/requests','POST',payload,expected=201)
    second=call('/api/requests','POST',payload,expected=201)
    a,b=first['id'],second['id']
    if (a==b or not all(re.fullmatch(r'[0-9a-f-]{36}',x) for x in (a,b))
            or first['status']!='NOUVELLE' or second['status']!='NOUVELLE'):
        raise ValueError('intake rejected')
    path='/api/admin/requests/'+a
    call(path,'PATCH',dict(status='QUALIFIEE',previous='NOUVELLE'),expected=401)
    changed=call(path,'PATCH',dict(status='QUALIFIEE',previous='NOUVELLE'),True)
    if changed!={'status':'QUALIFIEE'}:
        raise ValueError('status rejected')
    call(path,'PATCH',dict(status='GAGNEE',previous='NOUVELLE'),True,409)
    with conn_factory() as db:
        rows=db.execute('SELECT id,status FROM requests ORDER BY id').fetchall()
        if dict(rows)!={a:'QUALIFIEE',b:'NOUVELLE'}:
            raise ValueError('request persistence rejected')
        leads=dict((r[0],(r[1],r[2])) for r in db.execute(
            'SELECT request_id,opportunity_id,outcome FROM request_leads'))
        if (set(leads)!={a,b} or leads[a][0]!=leads[b][0]
                or leads[a][1]!='CREATED' or leads[b][1]!='DUPLICATE'
                or db.execute('SELECT count(*) FROM opportunities').fetchone()!=(1,)):
            raise ValueError('CRM deduplication rejected')
        if db.execute('SELECT status FROM opportunities').fetchall()!=[('PROSPECT',)]:
            raise ValueError('CRM status rejected')
        if db.execute('SELECT previous_status,new_status FROM request_events WHERE request_id=?',(a,)).fetchall()!=[('NOUVELLE','QUALIFIEE')]:
            raise ValueError('audit history rejected')
    # A qualified request promotes its existing lead, and a repeated
    # conversion must return the same opportunity without duplicate writes.
    call('/api/admin/requests/'+b+'/convert','POST',{},True,409)
    call(path+'/convert','POST',{},expected=401)
    converted=call(path+'/convert','POST',{},True,201)
    repeated=call(path+'/convert','POST',{},True,200)
    if (converted!=repeated or converted['opportunity_id']!=leads[a][0]
            or converted['status']!='QUALIFIE' or converted['quotes']!=0
            or converted['missions']!=0):
        raise ValueError('conversion rejected')
    directory='/api/admin/crm/organizations'
    organizations=call(directory,authorized=True)
    if organizations['total']!=1 or len(organizations['items'])!=1:
        raise ValueError('organization count rejected')
    org=organizations['items'][0]
    if org['name']!=payload['org'] or org['kind']!='PROSPECT' or org['opportunities']!=1:
        raise ValueError('organization link rejected')
    fields=dict(name='  SYNTHETIC   ORGANIZATION ',kind='PROSPECT',country='',notes='')
    call(directory,'POST',fields,True,409)
    call(directory+'/'+org['id']+'/convert','POST',{'version':org['version']},True,409)
    with conn_factory() as db:
        if db.execute('SELECT count(*) FROM opportunities').fetchone()!=(1,):
            raise ValueError('duplicate opportunity')
        if db.execute('SELECT request_id,opportunity_id FROM request_opportunities').fetchall()!=[(a,leads[a][0])]:
            raise ValueError('conversion trace rejected')
        if db.execute('SELECT opportunity_id,organization_id FROM organization_links').fetchall()!=[(leads[a][0],org['id'])]:
            raise ValueError('organization trace rejected')
        if db.execute('SELECT kind FROM organizations').fetchall()!=[('PROSPECT',)]:
            raise ValueError('premature client conversion')
    # Quote lifecycle: server-side arithmetic, transmission before acceptance,
    # version protection, then explicitly convert the won organization.
    oid=leads[a][0]
    quote=dict(opportunity_id=oid,title='Synthetic quote',scope='Synthetic scope',
        mode='REGIE',currency='EUR',days='10',rate='500',daily_cost='300',
        expenses='100',fixed_price='0',status='BROUILLON',
        valid_until=(date.today()+timedelta(days=30)).isoformat(),terms='Synthetic terms')
    quotes='/api/admin/quotes'
    created=call(quotes,'POST',quote,True,201)
    amounts=dict(revenue='5000.00',direct_cost='3100.00',margin='1900.00',margin_pct='38.00')
    if created['version']!=1 or any(created[k]!=v for k,v in amounts.items()):
        raise ValueError('quote arithmetic rejected')
    qpath=quotes+'/'+created['id']
    proposed=call(qpath,'PATCH',dict(quote,status='PROPOSE',version=1),True)
    if proposed['version']!=2:
        raise ValueError('quote proposal rejected')
    transmission=qpath+'/transmission'
    decision=dict(version=2,action='ACCEPTE',evidence='Synthetic acceptance')
    call(transmission,'POST',decision,True,409)
    sent=dict(version=2,action='TRANSMIS',evidence='Synthetic transmission')
    if call(transmission,'POST',sent,True)!={'status':'TRANSMIS'}:
        raise ValueError('transmission rejected')
    call(transmission,'POST',sent,True,409)
    if call(transmission,'POST',decision,True)!={'status':'ACCEPTE'}:
        raise ValueError('acceptance rejected')
    call(qpath,'PATCH',dict(quote,status='PROPOSE',version=3),True,409)
    with conn_factory() as db:
        import crm
        keys=list(crm.FIELDS)
        row=db.execute('SELECT '+','.join(keys)+',version FROM opportunities WHERE id=?',(oid,)).fetchone()
        update=dict(zip(keys,row[:-1]),version=row[-1])
    won=call('/api/admin/crm/'+oid,'PATCH',dict(update,status='GAGNE'),True)
    if won['id']!=oid or won['version']!=update['version']+1:
        raise ValueError('won opportunity rejected')
    client_path=directory+'/'+org['id']+'/convert'
    client=call(client_path,'POST',{'version':org['version']},True)
    if client!={'id':org['id'],'kind':'CLIENT','version':org['version']+1}:
        raise ValueError('client conversion rejected')
    call(client_path,'POST',{'version':client['version']},True,409)
    with conn_factory() as db:
        if db.execute('SELECT status,version FROM quotes WHERE id=?',(created['id'],)).fetchone()!=('ACCEPTE',3):
            raise ValueError('quote state rejected')
        if db.execute('SELECT version FROM quote_events WHERE quote_id=? ORDER BY version',(created['id'],)).fetchall()!=[(1,),(2,),(3,)]:
            raise ValueError('quote history rejected')
        if db.execute('SELECT decision FROM quote_decisions WHERE quote_id=?',(created['id'],)).fetchall()!=[('ACCEPTE',)]:
            raise ValueError('quote decision rejected')
        if db.execute('SELECT organization_id,opportunity_id,version FROM organization_conversions').fetchall()!=[(org['id'],oid,client['version'])]:
            raise ValueError('client history rejected')
    # Contract and mission qualification: no mission before signed evidence.
    consultant=dict(name='Synthetic consultant',email='consultant@example.invalid',
        role='Data engineer',skills='SQL',location='Synthetic location',experience='5',
        availability='Immediate',notes='',status='DISPONIBLE')
    cid=call('/api/admin/consultants','POST',consultant,True,201)['id']
    today=date.today().isoformat()
    mission=dict(quote_id=created['id'],consultant_id=cid,
        contract_ref='SYNTHETIC-CONTRACT-001',start_date=today,
        end_date=(date.today()+timedelta(days=10)).isoformat())
    missions='/api/admin/missions'
    call(missions,'POST',mission,True,409)
    contract=dict(version=3,reference=mission['contract_ref'],signed_date=today,
                  evidence='Synthetic signed contract evidence')
    call(qpath+'/contract','POST',contract,expected=401)
    call(qpath+'/contract','POST',dict(contract,version=2),True,409)
    call(qpath+'/contract','POST',contract,True,201)
    call(qpath+'/contract','POST',contract,True,409)
    call(missions,'POST',dict(mission,contract_ref='WRONG'),True,409)
    eligible=call(missions+'/eligible',authorized=True)
    if [r['id'] for r in eligible['items']]!=[created['id']]:
        raise ValueError('eligible mission rejected')
    mid=call(missions,'POST',mission,True,201)['id']
    call(missions,'POST',mission,True,409)
    if call(missions+'/eligible',authorized=True)['items']:
        raise ValueError('used quote still eligible')
    activity=dict(work_date=today,worked='1',billable='1',expenses='20',
                  description='Synthetic work only')
    aid=call(missions+'/'+mid+'/activity','POST',activity,True,201)['id']
    call(missions+'/'+mid+'/activity','POST',activity,True,409)
    call(missions+'/'+mid,'PATCH',{'status':'TERMINE'},True,409)
    call(missions+'/activity/'+aid,'PATCH',{'status':'VALIDE'},True)
    call(missions+'/activity/'+aid,'PATCH',{'status':'VALIDE'},True,409)
    listing=call(missions,authorized=True)
    if listing['total']!=1 or len(listing['items'])!=1:
        raise ValueError('mission listing rejected')
    item=listing['items'][0]
    expected=dict(mission_id=mid,actual_cost='320.00',billable_revenue='500.00',
                  actual_margin='180.00',planned_margin='1900.00')
    if any(item[k]!=v for k,v in expected.items()):
        raise ValueError('mission arithmetic rejected')
    with conn_factory() as db:
        if db.execute('SELECT quote_id,quote_version,reference FROM signed_contracts').fetchall()!=[(created['id'],3,contract['reference'])]:
            raise ValueError('contract history rejected')
        if db.execute('SELECT quote_id,opportunity_id,consultant_id,status FROM missions').fetchall()!=[(created['id'],oid,cid,'ACTIVE')]:
            raise ValueError('mission trace rejected')
        if db.execute('SELECT mission_id,status FROM activity').fetchall()!=[(mid,'VALIDE')]:
            raise ValueError('activity trace rejected')
        if db.execute('SELECT entity_id,event FROM mission_events ORDER BY id').fetchall()!=[(mid,'MISSION_CREEE'),(aid,'CRA_SOUMIS'),(aid,'CRA_VALIDE')]:
            raise ValueError('mission events rejected')
    # Billing qualification: only validated activity is billable.
    from decimal import Decimal
    billing='/api/admin/billing'
    due=(date.today()-timedelta(days=1)).isoformat()
    invoice=dict(mission_id=mid,reference='SYNTHETIC-INV-001',amount='500',due_date=due)
    call(billing+'/invoices','POST',dict(invoice,amount='501'),True,409)
    iid=call(billing+'/invoices','POST',invoice,True,201)['id']
    call(billing+'/invoices','POST',dict(invoice,reference='SYNTHETIC-INV-002',amount='1'),True,409)
    schedule=dict(mission_id=mid,label='Synthetic billing schedule',kind='PERIODIQUE',
                  amount='500',due_date=due)
    sid=call(billing+'/schedule','POST',schedule,True,201)['id']
    call(billing+'/schedule','POST',schedule,True,409)
    call(billing+'/schedule/'+sid,'PATCH',{'invoice_reference':invoice['reference']},True)
    call(billing+'/schedule/'+sid,'PATCH',{'invoice_reference':invoice['reference']},True,409)
    payment=dict(invoice_id=iid,reference='SYNTHETIC-PAY-001',amount='200',paid_date=today)
    call(billing+'/payments','POST',payment,expected=401)
    pid=call(billing+'/payments','POST',payment,True,201)['id']
    call(billing+'/payments','POST',payment,True,409)
    call(billing+'/payments','POST',dict(payment,reference='SYNTHETIC-OVERPAY',amount='301'),True,409)
    receivables=call(billing+'/receivables',authorized=True)
    if (receivables['total']!=1 or receivables['items'][0]['id']!=iid
            or Decimal(receivables['items'][0]['balance'])!=Decimal('300')
            or receivables['items'][0]['bucket']!='d1_30'
            or Decimal(receivables['aging']['EUR']['d1_30'])!=Decimal('300')):
        raise ValueError('receivables rejected')
    reminder=dict(invoice_id=iid,channel='AUTRE',note='Synthetic reminder, no delivery')
    rid=call(billing+'/reminders','POST',reminder,True,201)['id']
    final_payment=call(billing+'/payments','POST',
        dict(payment,reference='SYNTHETIC-PAY-002',amount='300'),True,201)['id']
    call(billing+'/reminders','POST',reminder,True,409)
    if call(billing+'/receivables',authorized=True)['total']!=0:
        raise ValueError('paid invoice still outstanding')
    paid=call(billing+'?state=PAID',authorized=True)
    if paid['total']!=1 or paid['items'][0]['id']!=iid:
        raise ValueError('paid filter rejected')
    totals=paid['totals']['EUR']
    if any(Decimal(totals[k])!=Decimal(v) for k,v in
           dict(invoiced='500',paid='500',balance='0',overdue='0').items()):
        raise ValueError('billing totals rejected')
    contracts=call(billing+'/contracts',authorized=True)
    if contracts['total']!=1 or contracts['items'][0]['mission_id']!=mid:
        raise ValueError('contract finance rejected')
    summary=contracts['items'][0]
    if any(Decimal(summary[k])!=Decimal(v) for k,v in
           dict(earned='500',invoiced='500',paid='500',balance='0',
                remaining_billable='0',earned_margin='180').items()):
        raise ValueError('contract finance totals rejected')
    with conn_factory() as db:
        if db.execute('SELECT state,invoice_id FROM billing_schedule WHERE id=?',(sid,)).fetchone()!=('RAPPROCHE',iid):
            raise ValueError('schedule trace rejected')
        if db.execute('SELECT entity_id,event FROM billing_events ORDER BY id').fetchall()!=[
            (iid,'CREANCE_ENREGISTREE'),(sid,'ECHEANCE_PLANIFIEE'),(sid,'ECHEANCE_RAPPROCHEE'),
            (pid,'PAIEMENT_ENREGISTRE'),(rid,'RELANCE_MANUELLE'),(final_payment,'PAIEMENT_ENREGISTRE')]:
            raise ValueError('billing history rejected')
    return dict(invoice_limit=True,schedule_reconciliation=True,payment_protection=True,
                receivables_aging=True,manual_reminder=True,financial_totals=True,
                contract_registration=True,contract_version_protection=True,
                mission_creation=True,mission_duplicate_refused=True,
                activity_approval=True,mission_arithmetic=True,
                quote_arithmetic=True,quote_transmission=True,quote_acceptance=True,
                quote_version_protection=True,won_opportunity=True,client_conversion=True,
                request_conversion=True,conversion_idempotent=True,
                organization_link=True,organization_deduplication=True,
                premature_client_conversion_refused=True,intake=True,crm_deduplication=True,status_transition=True,
                authorization_negative=True,optimistic_conflict=True)
