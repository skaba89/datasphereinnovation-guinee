"""Exercise the actual JavaScript CMS draft verifier using Node and synthetic data."""
import shutil
import subprocess
import unittest
from pathlib import Path

class CMSDraftIntegrityEvidenceTests(unittest.TestCase):
    def test_draft_tampering_and_publication_flag(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node runtime unavailable")
        code = """
import assert from 'node:assert/strict';
import {createDesignDraft,verifyDesignDraft} from './scripts/public-design-draft.mjs';
import {defaultTypography} from './scripts/public-typography.mjs';
import {defaultHomeOrder} from './scripts/public-home-layout.mjs';
import {defaultNavigationOrder} from './scripts/public-navigation.mjs';
import {defaultSubmenuOrder} from './scripts/public-submenus.mjs';
const draft=createDesignDraft(null,[],[],defaultTypography,null,defaultHomeOrder,defaultNavigationOrder,defaultSubmenuOrder);
assert.equal(draft.schema_version,5);
assert.deepEqual(verifyDesignDraft(draft,[]),draft);
assert.throws(()=>verifyDesignDraft({...draft,publication_authorized:true},[]));
assert.throws(()=>verifyDesignDraft({...draft,status:'PUBLISHED'},[]));
assert.throws(()=>verifyDesignDraft({...draft,id:'0'.repeat(64)},[]));
assert.throws(()=>verifyDesignDraft({...draft,unexpected:true},[]));
"""
        result = subprocess.run([node, "--input-type=module", "-e", code],
                                cwd=Path(__file__).resolve().parent,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
