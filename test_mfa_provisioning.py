import base64
import unittest
from urllib.parse import parse_qs, unquote, urlsplit
from xml.etree import ElementTree

from mfa_provisioning import ISSUER, provisioning_image, provisioning_uri


class MfaProvisioningTests(unittest.TestCase):
    def test_uri_matches_existing_totp_contract(self):
        secret = 'A' * 32
        uri = urlsplit(provisioning_uri('fictional.qa', secret))
        self.assertEqual((uri.scheme, uri.netloc), ('otpauth', 'totp'))
        self.assertEqual(unquote(uri.path), '/' + ISSUER + ':fictional.qa')
        self.assertEqual(parse_qs(uri.query), {
            'secret': [secret], 'issuer': [ISSUER], 'algorithm': ['SHA1'],
            'digits': ['6'], 'period': ['30']})

    def test_real_svg_local_and_distinct(self):
        image = provisioning_image('fictional.qa', 'A' * 32)
        prefix, encoded = image.split(',', 1)
        self.assertEqual(prefix, 'data:image/svg+xml;base64')
        svg = ElementTree.fromstring(base64.b64decode(encoded, validate=True))
        self.assertEqual(svg.tag, '{http://www.w3.org/2000/svg}svg')
        self.assertIsNotNone(svg.find('{http://www.w3.org/2000/svg}path'))
        self.assertNotEqual(image, provisioning_image('fictional.qa', 'B' * 32))

    def test_invalid_inputs(self):
        for username, secret in [('bad/name', 'A'*32), ('fictional.qa', 'invalid')]:
            with self.assertRaises(ValueError):
                provisioning_uri(username, secret)
