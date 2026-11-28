import unittest

import test_rec_rehearsal_orchestrator as fixtures
from rec_isolated_docker_plan import plan


class IsolatedDockerPlanTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.RehearsalTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        record=self.f.backup(self.f.prepare())
        self.record=self.f.approve(self.f.envelope(record))
        self.source=self.f.f.active
        self.target=self.f.f.candidate

    def review(self,**kwargs):
        result=plan(self.record,self.source,self.target,expected_head=kwargs.get('head',self.record['head']))
        for flag in ('activation_authorized','activation_executed','startup_authorized','production_authorized'):
            self.assertFalse(result[flag])
        return result

    def test_nominal_isolation(self):
        result=self.review()
        self.assertEqual(result['status'],'PASS')
        spec=result['spec']
        self.assertEqual(spec['network'],'none')
        self.assertEqual(spec['published_ports'],[])
        self.assertEqual(spec['bind_mounts'],[])
        self.assertEqual(spec['named_volumes'],[])
        self.assertTrue(spec['read_only'])
        self.assertTrue(spec['synthetic_data_only'])
        self.assertEqual(spec['image_id'],self.target['image_id'])
        self.assertEqual(spec['name'],'dsig-isolated-rehearsal-'+self.record['transaction_id'])
        self.assertEqual(set(spec['environment']),{'DSIG_ENV','PYTHONDONTWRITEBYTECODE'})

    def test_deterministic(self):
        self.assertEqual(self.review(),self.review())

    def test_wrong_head(self):
        self.assertEqual(self.review(head='0'*64)['status'],'BLOCKED')

    def test_prod_rejected(self):
        self.target=dict(self.target,environment='PROD')
        self.assertEqual(self.review()['status'],'BLOCKED')

    def test_mutable_tag_rejected(self):
        self.target=dict(self.target,image_id='candidate:latest')
        self.assertEqual(self.review()['status'],'BLOCKED')

    def test_same_image_rejected(self):
        self.target=dict(self.target,image_id=self.source['image_id'])
        self.assertEqual(self.review()['status'],'BLOCKED')

    def test_wrong_target(self):
        self.target=dict(self.target,release_id='0'*40)
        self.assertEqual(self.review()['status'],'BLOCKED')

    def test_startup_authorization_rejected(self):
        self.target=dict(self.target,startup_authorized=True)
        self.assertEqual(self.review()['status'],'BLOCKED')
