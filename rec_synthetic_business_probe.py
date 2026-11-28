"""Fixed synthetic intake/CRM scenario for the isolated application probe.

No external mail delivery, no live credentials, no existing database.
"""
import json
import re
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
    return dict(request_conversion=True,conversion_idempotent=True,
                organization_link=True,organization_deduplication=True,
                premature_client_conversion_refused=True,intake=True,crm_deduplication=True,status_transition=True,
                authorization_negative=True,optimistic_conflict=True)
