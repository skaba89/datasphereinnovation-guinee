"""Pure dynamic REC notification policy; no network, secrets or remediation.

Persist the returned state only after confirmed delivery (or no notification).
Caller must serialize evaluation and delivery. Time is UTC epoch seconds.
"""
import hashlib
import json
import re

TOP = {'registry','canonical_file','runtime','registry_stable','journal'}
RUNTIME = {'manifest','canonical_config','identity','health','isolation','limits',
           'networks','mounts','port','environment','candidate_prod_locked',
           'prod_port_closed','resources','stable_identity'}
FLAGS = dict(automatic_remediation=False,activation_executed=False,
             startup_authorized=False,production_authorized=False)
REPEAT_SECONDS = 1800
DEFER_SECONDS = 300


def initial():
    return dict(schema=1,fingerprint=None,last_sent=None,deferred_since=None)


def evaluate(report, state, *, now):
    if type(now) is not int or now<0:
        raise ValueError('invalid time')
    if (not isinstance(state,dict) or set(state)!=set(initial())
            or type(state['schema']) is not int or state['schema']!=1):
        raise ValueError('invalid state')
    fingerprint=state['fingerprint']
    last=state['last_sent']
    deferred=state['deferred_since']
    if ((fingerprint is None)!=(last is None)
            or (fingerprint is not None and (not isinstance(fingerprint,str) or not re.fullmatch(r'[0-9a-f]{64}',fingerprint)))
            or any(v is not None and (type(v) is not int or not 0<=v<=now) for v in (last,deferred))):
        raise ValueError('invalid state values or clock regression')
    next_state=dict(state)
    status=report.get('status') if isinstance(report,dict) else None
    causes=[]
    valid=(isinstance(report,dict) and report.get('scope')=='dynamic_rec_monitor'
           and all(report.get(k) is False for k in FLAGS)
           and isinstance(report.get('checks'),dict) and set(report['checks'])==TOP
           and all(type(v) is bool for v in report['checks'].values())
           and isinstance(report.get('runtime_checks'),dict)
           and set(report['runtime_checks']) in (set(),RUNTIME)
           and all(type(v) is bool for v in report['runtime_checks'].values()))
    if not valid:
        causes=['invalid_monitor_report']
    elif status=='DEFERRED' and report.get('reason')=='deployment_lock_busy':
        if deferred is None:
            next_state['deferred_since']=now
        if now-next_state['deferred_since']<DEFER_SECONDS:
            return dict(action='NONE',message=None,next_state=next_state,**FLAGS)
        causes=['deployment_lock_prolonged']
    else:
        next_state['deferred_since']=None
        if status=='PASS' and all(report['checks'].values()) and set(report['runtime_checks'])==RUNTIME and all(report['runtime_checks'].values()):
            if fingerprint is None:
                return dict(action='NONE',message=None,next_state=next_state,**FLAGS)
            next_state.update(fingerprint=None,last_sent=None)
            return dict(action='RECOVERY',message='DSIG REC: supervision dynamique rétablie.',
                        next_state=next_state,**FLAGS)
        causes=sorted(['monitor:'+k for k,v in report['checks'].items() if not v]
                      +['runtime:'+k for k,v in report['runtime_checks'].items() if not v])
        if status!='FAIL' or not causes:
            causes=['inconsistent_monitor_report']
    current=hashlib.sha256(json.dumps(causes,separators=(',',':')).encode()).hexdigest()
    if current==fingerprint and now-last<REPEAT_SECONDS:
        return dict(action='NONE',message=None,next_state=next_state,**FLAGS)
    action='REMINDER' if current==fingerprint else 'INCIDENT'
    next_state.update(fingerprint=current,last_sent=now)
    # Only allowlisted check identifiers enter the message, never raw report values.
    return dict(action=action,message='DSIG REC: '+action+' - '+', '.join(causes),
                next_state=next_state,**FLAGS)
