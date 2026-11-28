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
    return dict(intake=True,crm_deduplication=True,status_transition=True,
                authorization_negative=True,optimistic_conflict=True)
