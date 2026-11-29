import unittest
from rec_atomic_pointer_rehearsal import rehearse

class AtomicPointerTests(unittest.TestCase):
    def test_nominal(self):
        r=rehearse()
        self.assertEqual(r['status'],'PASS')
        self.assertTrue(r['fixture_pointer_updated'])
        self.assertFalse(r['installed_registry_modified'])
    def test_stale(self):
        r=rehearse(stale=True)
        self.assertEqual(r['status'],'BLOCKED')
        self.assertTrue(r['original_preserved'])
    def test_interrupt_before_replace(self):
        r=rehearse(interrupt=True)
        self.assertEqual(r['status'],'BLOCKED')
        self.assertTrue(r['original_preserved'])
    def test_invalid_selector(self):
        with self.assertRaises(ValueError):
            rehearse(stale=1)
