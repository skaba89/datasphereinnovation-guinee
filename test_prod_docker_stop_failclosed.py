import json
import unittest
from unittest.mock import patch
from prod_private_docker_actions import actions

class DockerStopFailclosedTests(unittest.TestCase):
    cid='a'*64
    image='sha256:'+'b'*64
    def observation(self,state='running',project='dsig-prod'):
        return json.dumps(dict(Id=self.cid,Image=self.image,State=state,
            Config={'Labels':{'com.docker.compose.project':project,'com.docker.compose.service':'app'}}))
    def test_other_project_never_stopped(self):
        with patch('prod_private_docker_actions.os.geteuid',return_value=0), patch('prod_private_docker_actions.acquisition.command',return_value=self.observation(project='dsig-rec')) as cmd:
            _,stop=actions(container_id=self.cid,image_id=self.image,approved_digest='c'*64)
            with self.assertRaises(ValueError):
                stop(self.cid)
            self.assertEqual(cmd.call_count,1)
    def test_stop_not_confirmed(self):
        with patch('prod_private_docker_actions.os.geteuid',return_value=0), patch('prod_private_docker_actions.acquisition.command',side_effect=[self.observation(),'',
                self.observation()]) as cmd:
            _,stop=actions(container_id=self.cid,image_id=self.image,approved_digest='c'*64)
            with self.assertRaises(ValueError):
                stop(self.cid)
            self.assertEqual(cmd.call_args_list[1].args[0],['container','stop','--time','15',self.cid])
    def test_created_no_stop(self):
        with patch('prod_private_docker_actions.os.geteuid',return_value=0), patch('prod_private_docker_actions.acquisition.command',return_value=self.observation('created')) as cmd:
            _,stop=actions(container_id=self.cid,image_id=self.image,approved_digest='c'*64)
            stop(self.cid)
            self.assertEqual(cmd.call_count,1)
