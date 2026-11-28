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
    return dict(quote_arithmetic=True,quote_transmission=True,quote_acceptance=True,
                quote_version_protection=True,won_opportunity=True,client_conversion=True,
                request_conversion=True,conversion_idempotent=True,
                organization_link=True,organization_deduplication=True,
                premature_client_conversion_refused=True,intake=True,crm_deduplication=True,status_transition=True,
                authorization_negative=True,optimistic_conflict=True)
