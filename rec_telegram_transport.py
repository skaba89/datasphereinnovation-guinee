"""Bounded HTTPS Telegram transport for REC alerts. No automatic sends.

True means Telegram accepted the message, not that a human read it.
Never log credentials, response bodies or transport exceptions.
"""
import http.client
import json
import re
import ssl

HOST='api.telegram.org'
MAX_RESPONSE=65536
TIMEOUT=10


def send(token,chat_id,message,*,connection_factory=http.client.HTTPSConnection):
    if (not isinstance(token,str) or not re.fullmatch(r'[0-9]{5,20}:[A-Za-z0-9_-]{20,100}',token)
            or not isinstance(chat_id,str) or not re.fullmatch(r'-?[1-9][0-9]{0,19}',chat_id)
            or not isinstance(message,str) or not message.startswith('DSIG REC: ')
            or not 1<=len(message)<=4096):
        return False
    connection=None
    try:
        payload=json.dumps({'chat_id':chat_id,'text':message,
                            'link_preview_options':{'is_disabled':True}},
                           ensure_ascii=False).encode('utf-8')
        connection=connection_factory(HOST,443,timeout=TIMEOUT,context=ssl.create_default_context())
        connection.request('POST','/bot'+token+'/sendMessage',body=payload,
                           headers={'Content-Type':'application/json','Accept':'application/json'})
        response=connection.getresponse()
        if response.status!=200:
            return False
        raw=response.read(MAX_RESPONSE+1)
        if len(raw)>MAX_RESPONSE:
            return False
        data=json.loads(raw)
        if not isinstance(data,dict) or data.get('ok') is not True:
            return False
        result=data.get('result')
        return (isinstance(result,dict) and type(result.get('message_id')) is int
                and result['message_id']>0 and isinstance(result.get('chat'),dict)
                and type(result['chat'].get('id')) is int
                and str(result['chat']['id'])==chat_id)
    except Exception:
        return False
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass
