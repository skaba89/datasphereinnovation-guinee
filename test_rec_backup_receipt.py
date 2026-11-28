import unittest
from rec_backup_receipt import validate


class BackupReceiptTests(unittest.TestCase):
    def setUp(self):
        self.expected = dict(transaction_id='a'*32,source='b'*40,target='c'*40,
                             image_id='sha256:'+'d'*64,container_id='e'*64,
                             started_at='2026-11-28T12:00:00Z',archive_sha256='f'*64)
        self.receipt = dict(self.expected,schema_version=1,environment='REC',
                            encrypted=True,restore_verified=True,cleanup_verified=True,
                            production_authorized=False,startup_authorized=False,activation_executed=False)

    def check(self, status):
        result=validate(self.receipt,**self.expected)
        self.assertEqual(result['status'],status)
        for key in ('production_authorized','startup_authorized','activation_authorized','activation_executed'):
            self.assertIs(result[key],False)

    def test_nominal(self):
        self.check('PASS')

    def test_wrong_transaction(self):
        self.receipt['transaction_id']='1'*32
        self.check('FAIL')

    def test_wrong_source(self):
        self.receipt['source']='1'*40
        self.check('FAIL')

    def test_replaced_container(self):
        self.receipt['container_id']='1'*64
        self.check('FAIL')

    def test_restarted_container(self):
        self.receipt['started_at']='2026-11-28T13:00:00Z'
        self.check('FAIL')

    def test_wrong_image(self):
        self.receipt['image_id']='sha256:'+'1'*64
        self.check('FAIL')

    def test_archive_changed(self):
        self.receipt['archive_sha256']='1'*64
        self.check('FAIL')

    def test_unencrypted(self):
        self.receipt['encrypted']=False
        self.check('FAIL')

    def test_restore_failed(self):
        self.receipt['restore_verified']=False
        self.check('FAIL')

    def test_cleanup_failed(self):
        self.receipt['cleanup_verified']=False
        self.check('FAIL')

    def test_prod_source(self):
        self.receipt['environment']='PROD'
        self.check('FAIL')

    def test_prod_authorization(self):
        self.receipt['production_authorized']=True
        self.check('FAIL')
