"""Real filesystem rehearsal only, using the existing synthetic registry fixture."""
import os
import tempfile
import unittest
from pathlib import Path
from rec_registry_reader import sha
from rec_inactive_candidate_plan import review
from rec_transaction_journal import canonical
import test_rec_registry_reader as fixtures

class DurableRegistrationTests(unittest.TestCase):
    def test_publish_new_candidate_preserves_active(self):
        f=fixtures.RegistryTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        # Move the existing synthetic candidate outside the fixture registry.
        target=f.fixture.b
        with tempfile.TemporaryDirectory(dir=f.root.parent) as stage:
            staged=Path(stage)/target
            os.rename(f.root/target,staged)
            manifest=f.fixture.candidate
            config=f.fixture.after
            with f.registry() as registry:
                before=registry.active()[1]
                result=review(registry,manifest,config)
                self.assertEqual(result['status'],'PASS')
                self.assertEqual(registry.active()[1],before)
                for filename in ('manifest.json','compose.approved.json','SHA256SUMS'):
                    with (staged/filename).open('rb') as stream:
                        os.fsync(stream.fileno())
                fd=os.open(staged,os.O_RDONLY|os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
                self.assertFalse((f.root/target).exists())
                os.rename(staged,f.root/target)
                os.fsync(registry.fd)
                self.assertEqual(registry.release(target),(manifest,config))
                self.assertEqual(registry.active()[1],before)
                self.assertFalse(next(x for x in registry.inventory() if x['release_id']==target)['active'])
                self.assertEqual(review(registry,manifest,config)['status'],'BLOCKED')
