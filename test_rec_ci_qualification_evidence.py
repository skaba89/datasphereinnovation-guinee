import copy
import hashlib
import json
import unittest
from rec_ci_qualification_evidence import bind,LIFECYCLE

class CIEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.identity=dict(revision='a'*40,image='sha256:'+'b'*64,
            repository='skaba89/datasphereinnovation-guinee',run_id='123',attempt='1',
            event='push',ref='refs/heads/main')
        self.report=dict(revision=self.identity['revision'],image_id=self.identity['image'],
            scope='github_hosted_synthetic_docker',existing_inventory_unchanged=True,
            fixture_journal=True,lifecycle=copy.deepcopy(LIFECYCLE),
            production_authorized=False,activation_executed=False)

    def raw(self):
        return json.dumps(self.report).encode()

    def test_binding(self):
        raw=self.raw()
        result=bind(raw,**self.identity)
        self.assertEqual(result['report_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertTrue(result['exact_main_push'])
        for key in ('workflow_success_verified','provenance_authenticated',
                    'vps_image_equivalence_verified','operational_permit'):
            self.assertIs(result[key],False)

    def test_pr_not_main(self):
        result=bind(self.raw(),**(self.identity|dict(event='pull_request',ref='refs/pull/42/merge')))
        self.assertFalse(result['exact_main_push'])

    def test_wrong_image(self):
        with self.assertRaises(ValueError):
            bind(self.raw(),**(self.identity|dict(image='sha256:'+'c'*64)))

    def test_nested_type_and_cleanup(self):
        for value in (False,1):
            self.report['lifecycle']['checks']['cleanup']=value
            with self.assertRaises(ValueError):
                bind(self.raw(),**self.identity)

    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            bind(b'{"revision":"x",'+self.raw()[1:],**self.identity)

    def test_wrong_repo_or_event(self):
        for update in (dict(repository='other/repo'),dict(event='workflow_dispatch'),dict(attempt='0')):
            with self.assertRaises(ValueError):
                bind(self.raw(),**(self.identity|update))
