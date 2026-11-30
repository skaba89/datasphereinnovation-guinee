import unittest
from rec_offline_row_content import encode

class OfflineEncodingBoundaryTests(unittest.TestCase):
    def test_numeric_and_binary_types(self):
        values=[None,0,1,-1,1.0,0.0,-0.0,'1','',b'1',b'',b'\x00',2**63-1,-2**63]
        encoded=[encode(v) for v in values]
        self.assertEqual(len(encoded),len(set(encoded)))
    def test_unicode_and_field_boundaries(self):
        self.assertNotEqual(encode('é'),encode('e\u0301'))
        self.assertNotEqual(encode(b'a')+encode(b'bc'),encode(b'ab')+encode(b'c'))
        with self.assertRaises(ValueError):
            encode([])
