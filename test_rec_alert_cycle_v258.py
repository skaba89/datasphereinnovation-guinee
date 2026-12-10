"""Integration of durable dynamic alert state and simulated delivery receipts."""
import os
import tempfile
import unittest
from pathlib import Path
from rec_dynamic_alert_policy import TOP,RUNTIME,FLAGS
from rec_dynamic_alert_delivery import initialize,deliver

class CycleTests(unittest.TestCase):
    def test_recovery_retry_then_new_incident(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            initialize(root,owner=os.getuid())
            report=dict(status="FAIL",scope="dynamic_rec_monitor",checks=dict.fromkeys(TOP,True),runtime_checks=dict.fromkeys(RUNTIME,True),**FLAGS)
            report["checks"]["runtime"]=False
            report["runtime_checks"]["health"]=False
            sent=[]
            def run(now,accepted=True):
                return deliver(root,report,now=now,owner=os.getuid(),send=lambda msg: sent.append(msg) or accepted)
            self.assertEqual(run(100)["action"],"INCIDENT")
            self.assertEqual(run(101)["action"],"NONE")
            report["status"]="PASS"
            report["checks"]["runtime"]=True
            report["runtime_checks"]["health"]=True
            self.assertFalse(run(102,False)["state_committed"])
            self.assertEqual(run(103)["action"],"RECOVERY")
            self.assertEqual(run(104)["action"],"NONE")
            report["status"]="FAIL"
            report["checks"]["runtime"]=False
            report["runtime_checks"]["health"]=False
            self.assertEqual(run(105)["action"],"INCIDENT")
            self.assertEqual(len(sent),4)
