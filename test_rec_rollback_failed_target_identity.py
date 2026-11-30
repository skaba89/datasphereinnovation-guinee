import unittest
from unittest.mock import patch
from rec_rollback_failed_target_identity import review

class FailedTargetTests(unittest.TestCase):
    def test_exited_target_identity(self):
        target=dict(environment='REC',production_authorized=False,image_id='sha256:'+'1'*64,git_commit='a'*40)
        c=dict(Id='2'*64,Image=target['image_id'],Config={'Labels':{'org.opencontainers.image.revision':target['git_commit'],'com.docker.compose.project':'dsig-rec','com.docker.compose.service':'dsig'}},State=dict(Status='exited',StartedAt='time'))
        with patch('rec_rollback_failed_target_identity.inspect',return_value=c):
            self.assertEqual(review(target,expected_container_id=c['Id'])['status'],'PASS')
            self.assertEqual(review(target,expected_container_id='3'*64)['status'],'BLOCKED')
            c['Config']['Labels']['com.docker.compose.project']='dsig-prod'
            self.assertEqual(review(target,expected_container_id=c['Id'])['status'],'BLOCKED')
