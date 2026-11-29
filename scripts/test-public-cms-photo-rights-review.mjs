import assert from 'node:assert/strict';
import {submitPhotoRightsReview,decidePhotoRightsReview} from './public-cms-photo-rights-review.mjs';
const input={media_id:'photo1',sha256:'a'.repeat(64),category:'team',alt:{fr:'Équipe',en:'Team'},credit:'DSIG',rights_reference:'Référence interne'};
const r=submitPhotoRightsReview(input,{id:'alice',role:'editor'});
assert.throws(()=>decidePhotoRightsReview(r,{id:'alice',role:'reviewer'},'APPROVED'));
assert.throws(()=>decidePhotoRightsReview(r,{id:'bob',role:'viewer'},'APPROVED'));
const result=decidePhotoRightsReview(r,{id:'bob',role:'reviewer'},'APPROVED');assert.equal(result.status,'APPROVED');assert.equal(result.publication_authorized,false);
assert.throws(()=>decidePhotoRightsReview(result,{id:'bob',role:'reviewer'},'APPROVED'));
assert.throws(()=>decidePhotoRightsReview({...r,draft:{...r.draft,publication_authorized:true}},{id:'bob',role:'reviewer'},'APPROVED'));
