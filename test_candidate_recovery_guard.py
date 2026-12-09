import copy
import unittest
from candidate_recovery_guard import validate

class CandidateGuardTests(unittest.TestCase):
    def test_isolation(self):
        image="sha256:"+"a"*64
        c=dict(Name="/dsig-prod-candidate-candidate-1",Image=image,
            State=dict(Status="exited",OOMKilled=False),
            Config=dict(User="10001:10001",Labels={"com.docker.compose.project":"dsig-prod-candidate","com.docker.compose.service":"candidate"},Env=["DSIG_ENV=REC"]),
            HostConfig=dict(Privileged=False,ReadonlyRootfs=True,RestartPolicy={"Name":"no"},CapDrop=["ALL"],SecurityOpt=["no-new-privileges:true"],NetworkMode="dsig-prod-candidate_default",PortBindings={"8080/tcp":[{"HostIp":"127.0.0.1","HostPort":"8310"}]}),
            Mounts=[dict(Type="volume",Name="dsig-prod-candidate_candidate-data",Source="/var/lib/docker/volumes/dsig-prod-candidate_candidate-data/_data",Destination="/app/data",RW=True),dict(Type="bind",Source="/run/clamav",Destination="/run/dsig-clamav",RW=False)])
        self.assertFalse(validate(c,image)["startup_authorized"])
        for change in ("port","volume","oom","env"):
            d=copy.deepcopy(c)
            if change=="port": d["HostConfig"]["PortBindings"]["8080/tcp"][0]["HostIp"]="0.0.0.0"
            if change=="volume": d["Mounts"][0]["Name"]="dsig-prod_prod-data"
            if change=="oom": d["State"]["OOMKilled"]=True
            if change=="env": d["Config"]["Env"]=["DSIG_ENV=PROD"]
            with self.assertRaises(ValueError): validate(d,image)
