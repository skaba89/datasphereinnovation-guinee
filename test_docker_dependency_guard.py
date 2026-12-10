import unittest
from docker_dependency_guard import review

class DependenciesTests(unittest.TestCase):
    def test_stopped_container_dependency(self):
        cid="a"*64
        image="sha256:"+"b"*64
        p={"container":[cid],"image":["sha256:"+"c"*64]}
        inventory=[{"Id":cid,"Image":image,"State":{"Status":"created"}}]
        target={"kind":"image","id":image}
        with self.assertRaises(ValueError): review([target],p,inventory)
        target["id"]="sha256:"+"d"*64
        self.assertFalse(review([target],p,inventory)["deletion_authorized"])
        with self.assertRaises(ValueError): review([target],p,[])
