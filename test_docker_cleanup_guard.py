import unittest
from docker_cleanup_guard import evaluate

class CleanupGuardTests(unittest.TestCase):
    def test_explicit_only(self):
        p={"container":["a"*64],"image":["sha256:"+"b"*64]}
        t={"kind":"container","id":"c"*64}
        self.assertFalse(evaluate([t],p)["deletion_authorized"])
        for targets in ([dict(kind="container",id="a"*64)], [dict(kind="volume",id="data")], [dict(kind="container",id="abc")], [t,t], []):
            with self.assertRaises(ValueError): evaluate(targets,p)
        with self.assertRaises(ValueError): evaluate([t],{})
