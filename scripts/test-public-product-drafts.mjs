import assert from 'node:assert/strict';
import {productDrafts} from './public-product-drafts.mjs';
assert.equal(productDrafts.length,11);
assert.equal(new Set(productDrafts.map(p=>p.name)).size,11);
for(const p of productDrafts){assert.equal(p.availability,'UNVERIFIED');assert.equal(p.publication_authorized,false);assert.equal(p.public_demo,false);assert(p.fr.benefit&&p.en.benefit);}
