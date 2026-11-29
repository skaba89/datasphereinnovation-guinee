import unittest
from unittest.mock import patch
from prod_private_runtime_entrypoint import main

class RuntimeEntrypointIdentityTests(unittest.TestCase):
    def test_wrong_identity_never_runs_business(self):
        for pid,uid,gid in ((2,10001,10001),(1,0,10001),(1,10001,0)):
            with self.subTest(pid=pid,uid=uid,gid=gid), patch.dict('prod_private_runtime_entrypoint.os.environ',{'DSIG_ENV':'PROD','DSIG_CONTAINER':'1'},clear=True), patch('prod_private_runtime_entrypoint.os.getpid',return_value=pid), patch('prod_private_runtime_entrypoint.os.getuid',return_value=uid), patch('prod_private_runtime_entrypoint.os.getgid',return_value=gid), patch('prod_private_business_runtime.run') as run:
                with self.assertRaises(SystemExit):
                    main()
                run.assert_not_called()
    def test_admission_failure_redacted(self):
        with patch.dict('prod_private_runtime_entrypoint.os.environ',{'DSIG_ENV':'PROD','DSIG_CONTAINER':'1'},clear=True), patch('prod_private_runtime_entrypoint.os.getpid',return_value=1), patch('prod_private_runtime_entrypoint.os.getuid',return_value=10001), patch('prod_private_runtime_entrypoint.os.getgid',return_value=10001), patch('prod_private_business_runtime.run',side_effect=ValueError('synthetic sensitive detail')):
            with self.assertRaisesRegex(SystemExit,'PROD runtime admission failed'):
                main()
