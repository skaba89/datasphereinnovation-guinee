import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

import test_rec_isolated_docker_lifecycle as fixtures
from rec_isolated_docker_lifecycle import execute,APPLICATION_COMMAND,APPLICATION_RESULT


class DockerApplicationQualificationTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.LifecycleTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.obj['Config']['Cmd']=APPLICATION_COMMAND.copy()
        self.result=APPLICATION_RESULT.copy()

    def invoke(self,args):
        response=self.f.invoke(args)
        if args[1:3]==['container','start']:
            return json.dumps(self.result).encode()
        return response

    def run_app(self,application=True):
        f=self.f.f.f
        result=execute(f.record,f.source,f.target,expected_head=self.f.f.head,
                       invoke=self.invoke,application=application)
        self.assertFalse(result['operational_permit'])
        self.assertFalse(result['activation_executed'])
        self.assertIn(self.f.existing,self.f.ids)
        return result

    def test_nominal(self):
        result=self.run_app()
        self.assertEqual(result['status'],'PASS')
        self.assertEqual(result['scope'],'isolated_application_lifecycle')
        self.assertTrue(result['cleanup_independently_verified'])
        create=next(a for a in self.f.calls if a[1:3]==['container','create'])
        self.assertEqual(create[-3:],APPLICATION_COMMAND)

    def test_health_failure(self):
        self.result['health']=False
        self.assertEqual(self.run_app()['status'],'BLOCKED')

    def test_ready_failure(self):
        self.result['ready']=False
        self.assertEqual(self.run_app()['status'],'BLOCKED')

    def test_extra_output(self):
        self.result['extra']=True
        self.assertEqual(self.run_app()['status'],'BLOCKED')

    def test_boolean_not_integer(self):
        self.result['schema']=1
        self.assertEqual(self.run_app()['status'],'BLOCKED')

    def test_unexpected_command(self):
        self.f.obj['Config']['Cmd']=['unexpected']
        self.assertEqual(self.run_app()['status'],'BLOCKED')
        self.assertFalse(any(a[1:3]==['container','start'] for a in self.f.calls))

    def test_invalid_selector(self):
        self.assertEqual(self.run_app(application='yes')['status'],'BLOCKED')
        self.assertEqual(self.f.calls,[])

    def test_actual_isolated_python_entrypoint(self):
        script=Path(__file__).resolve().with_name('rec_isolated_application_probe.py')
        result=subprocess.run([sys.executable,'-I','-B',str(script)],
            env={**os.environ,'DSIG_ENV':'REC'},capture_output=True,timeout=40,check=True)
        self.assertEqual(json.loads(result.stdout),APPLICATION_RESULT)
