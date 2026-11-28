"""Explicit single-cycle REC monitoring and alert delivery.

No scheduling, installation, automatic remediation or production operation.
Dry run never sends or updates the alert ledger.
"""
import argparse
import json
import os
import time
from pathlib import Path

from rec_dynamic_monitor import sample
from rec_dynamic_alert_delivery import deliver
from rec_telegram_transport import send
from rec_registry_reader import checked_dir, read_private, decode

FLAGS=dict(automatic_remediation=False,activation_executed=False,
           startup_authorized=False,production_authorized=False)
STATE=Path('/var/lib/dsig-rec-dynamic-alerts')
CREDENTIALS=Path('/etc/dsig-rec/dynamic-telegram.json')


def credentials(path,owner):
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        checked_dir(fd,owner)
        data=decode(read_private(fd,path.name,owner))
        if not isinstance(data,dict) or set(data)!={'token','chat_id'}:
            raise ValueError('invalid credential schema')
        if not all(isinstance(v,str) and v for v in data.values()):
            raise ValueError('invalid credentials')
        return data
    finally:
        os.close(fd)


def cycle(*, notify=False, state=STATE, credential_path=CREDENTIALS, owner=0,
          observe=sample, transport=send):
    result=dict(status='FAIL',monitor_status='FAIL',notification_status='NOT_ATTEMPTED',
                action='NONE',delivery_confirmed=False,state_committed=False,**FLAGS)
    try:
        report=observe(journal_path=Path('/etc/dsig-rec/transactions'),owner=owner)
        status=report.get('status')
        if status not in ('PASS','FAIL','DEFERRED'):
            status='FAIL'
        result['monitor_status']=status
        if not notify:
            result.update(status=status,notification_status='DRY_RUN')
            return result
        secret=credentials(credential_path,owner)
        delivery=deliver(state,report,now=int(time.time()),owner=owner,
                         send=lambda message:transport(secret['token'],secret['chat_id'],message))
        result.update(notification_status=delivery['status'],action=delivery['action'],
                      delivery_confirmed=delivery['delivery_confirmed'],
                      state_committed=delivery['state_committed'])
        # A successful notification does not make an unhealthy monitor healthy.
        result['status']='FAIL' if 'FAIL' in (status,delivery['status']) else (
            'DEFERRED' if 'DEFERRED' in (status,delivery['status']) else 'PASS')
    except Exception:
        # Never print credentials, raw observations, or transport exceptions.
        pass
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--notify',action='store_true',help='explicitly enable Telegram delivery')
    args=parser.parse_args(argv)
    if os.geteuid()!=0:
        result=dict(status='FAIL',reason='root_required',**FLAGS)
    else:
        result=cycle(notify=args.notify)
    print(json.dumps(result,sort_keys=True))
    return 0 if result['status']=='PASS' else 75 if result['status']=='DEFERRED' else 1


if __name__=='__main__':
    raise SystemExit(main())
