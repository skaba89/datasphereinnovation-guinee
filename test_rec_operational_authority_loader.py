import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from rec_operational_authority_loader import load

class AuthorityLoaderTests(unittest.TestCase):
    def test_pins_and_permissions(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder).resolve()
            a,b=b'a'*32,b'b'*32
            x,y=[hashlib.sha256(v).hexdigest() for v in (a,b)]
            for name,raw in (('rec-operational-public.raw',a),('rec-operational-pin.sha256',x.encode()+b'\n'),('rec-authority-public.raw',b),('rec-authority-pin.sha256',y.encode()+b'\n')):
                f=p/name
                f.write_bytes(raw)
                f.chmod(0o600)
            args=dict(trusted_operational_pin=x,trusted_rehearsal_pin=y,owner=os.getuid())
            self.assertEqual(load(p,**args),a)
            with self.assertRaises(ValueError):
                load(p,**dict(args,trusted_rehearsal_pin=x))
            (p/'rec-operational-public.raw').chmod(0o644)
            with self.assertRaises(ValueError):
                load(p,**args)
