import assert from 'node:assert/strict';
import {campaigns} from './public-campaign-drafts.mjs';
for(const c of campaigns){assert.match(c.route,/^\/[a-z-]+\.html$/);assert.equal(c.source,'linkedin');assert.equal(c.publication_authorized,false);}
assert.equal(new Set(campaigns.map(c=>c.route)).size,campaigns.length);
