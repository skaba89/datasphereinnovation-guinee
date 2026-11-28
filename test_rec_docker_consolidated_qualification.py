import copy
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import test_rec_isolated_docker_lifecycle as fixtures
from rec_isolated_docker_lifecycle import execute,CONSOLIDATED_COMMAND,CONSOLIDATED_RESULT,qualification_command


class DockerConsolidatedQualificationTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.LifecycleTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.obj['Config']['Cmd']=CONSOLIDATED_COMMAND.copy()
        self.report=copy.deepcopy(CONSOLIDATED_RESULT)

    def invoke(self,args):
        result=self.f.invoke(args)
        return json.dumps(self.report).encode() if args[1:3]==['container','start'] else result

    def run_case(self,**kwargs):
        f=self.f.f.f
        result=execute(f.record,f.source,f.target,expected_head=self.f.f.head,
                       invoke=self.invoke,**(dict(consolidated=True)|kwargs))
        self.assertFalse(result['operational_permit'])
        self.assertFalse(result['activation_executed'])
        self.assertIn(self.f.existing,self.f.ids)
        return result

    def test_nominal(self):
        result=self.run_case()
        self.assertEqual(result['status'],'PASS')
        self.assertEqual(result['scope'],'isolated_consolidated_lifecycle')
        self.assertTrue(result['cleanup_independently_verified'])

    def test_nested_failure(self):
        self.report['checks']['security']=False
        self.assertEqual(self.run_case()['status'],'BLOCKED')

    def test_nested_integer_refused(self):
        self.report['checks']['security']=1
        self.assertEqual(self.run_case()['status'],'BLOCKED')

    def test_count_type_refused(self):
        self.report['security_tests']=25.0
        self.assertEqual(self.run_case()['status'],'BLOCKED')

    def test_conflicting_selectors(self):
        self.assertEqual(self.run_case(application=True)['status'],'BLOCKED')
        self.assertEqual(self.f.calls,[])

    def test_timeout_cleanup(self):
        self.f.timeout=True
        result=self.run_case()
        self.assertEqual(result['status'],'BLOCKED')
        self.assertTrue(result['cleanup_independently_verified'])

    def test_extended_timeout_only_for_attach(self):
        with patch('rec_isolated_docker_lifecycle.subprocess.run') as run:
            run.return_value.stdout=b'{}'
            qualification_command(['/usr/bin/docker','container','start','--attach','a'*64])
            self.assertEqual(run.call_args.kwargs['timeout'],180)

    def test_actual_isolated_entrypoint(self):
        script=Path(__file__).resolve().with_name('rec_consolidated_qualification.py')
        result=subprocess.run([sys.executable,'-I','-B',str(script)],
            env={**os.environ,'DSIG_ENV':'REC'},capture_output=True,timeout=180,check=True)
        self.assertEqual(json.loads(result.stdout),CONSOLIDATED_RESULT)
