"""Compare separately collected legacy and dynamic REC reports.

Legacy check identifiers must come from the actual reviewed host monitor, not
a fabricated mapping. This gate is read-only and never authorizes replacement.
"""
import re

from rec_dynamic_alert_policy import TOP,RUNTIME,FLAGS

GUARD=dict(legacy_replacement_authorized=False,installation_authorized=False,**FLAGS)
IDENTIFIER=re.compile(r'[A-Za-z0-9_.:-]{1,100}')
SHA=re.compile(r'[0-9a-f]{40}')
DIGEST=re.compile(r'[0-9a-f]{64}')


def qualify(legacy,dynamic,baseline,*,now,max_age=120):
    checks=dict.fromkeys(('baseline','legacy_coverage','legacy_healthy','dynamic_healthy',
                          'same_runtime','freshness'),False)
    try:
        if type(now) is not int or now<0 or type(max_age) is not int or not 1<=max_age<=120:
            raise ValueError('invalid time')
        names=baseline['check_ids']
        checks['baseline']=(set(baseline)=={'check_ids','monitor_sha256'}
            and isinstance(names,list) and len(names)==25 and len(set(names))==25
            and all(isinstance(x,str) and IDENTIFIER.fullmatch(x) for x in names)
            and bool(DIGEST.fullmatch(baseline['monitor_sha256'])))
        lc=legacy['checks']
        dc=dynamic['report']
        checks['legacy_coverage']=(checks['baseline'] and isinstance(lc,dict)
            and set(lc)==set(names) and all(type(v) is bool for v in lc.values())
            and legacy['monitor_sha256']==baseline['monitor_sha256'])
        checks['legacy_healthy']=checks['legacy_coverage'] and all(lc.values()) and legacy['status']=='PASS'
        checks['dynamic_healthy']=(dc['scope']=='dynamic_rec_monitor' and dc['status']=='PASS'
            and all(dc.get(k) is False for k in FLAGS)
            and set(dc['checks'])==TOP and all(v is True for v in dc['checks'].values())
            and set(dc['runtime_checks'])==RUNTIME and all(v is True for v in dc['runtime_checks'].values()))
        checks['same_runtime']=(bool(SHA.fullmatch(legacy['release']))
            and legacy['release']==dynamic['release']==dc['active_release']
            and bool(DIGEST.fullmatch(legacy['container_id']))
            and legacy['container_id']==dynamic['container_id']
            and isinstance(legacy['started_at'],str) and bool(legacy['started_at'])
            and legacy['started_at']==dynamic['started_at'])
        times=(legacy['observed_at'],dynamic['observed_at'])
        checks['freshness']=all(type(t) is int and 0<=now-t<=max_age for t in times)
    except (KeyError,TypeError,ValueError,AttributeError):
        pass
    return dict(status='PASS' if all(checks.values()) else 'BLOCKED',
                scope='parallel_monitor_evidence_review',checks=checks,
                live_evidence_authenticated=False,control_equivalence_proven=False,**GUARD)
