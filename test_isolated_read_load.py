"""Bounded concurrent HTTP workload against disposable synthetic data only."""
import json
import math
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from test_business_routes import BusinessServer

class IsolatedReadLoadTests(unittest.TestCase):
    def test_concurrent_reads(self):
        s=BusinessServer(self)
        s.chain("load-qa")
        token=s.session("COMMERCIAL")
        before=s.fingerprint()
        routes=("/api/admin/crm","/api/admin/crm/organizations","/api/admin/crm/catalogue")
        def read(i):
            start=time.monotonic()
            code,body=s.call("GET",routes[i%len(routes)],session=token)
            return code,json.loads(body),time.monotonic()-start
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(read,range(48)))
        durations=sorted(r[2] for r in results)
        p95=durations[math.ceil(.95*len(durations))-1]
        print(json.dumps(dict(scope="synthetic_loopback",requests=len(results),workers=8,
                              failures=sum(r[0]!=200 for r in results),p95_ms=round(p95*1000,2),
                              max_ms=round(max(durations)*1000,2),production_authorized=False)))
        self.assertTrue(all(code==200 and isinstance(body.get("items"),list) for code,body,_ in results))
        self.assertEqual(s.fingerprint(),before)
