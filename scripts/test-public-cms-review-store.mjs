import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {designFromConfig} from './public-design-config.mjs';
import {saveDesign} from './public-design-store.mjs';
import {storeReviewSubmission,storeReviewDecision,readStoredReview} from './public-cms-review-store.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-review-'));
try{
 const designs=path.join(root,'designs'),reviews=path.join(root,'reviews');fs.mkdirSync(reviews,{mode:0o700});
 const draft=designFromConfig({colors:null,assignments:[],editorial:{}},[]);saveDesign(designs,draft,[]);
 const editor={id:'alice',role:'editor'},reviewer={id:'bob',role:'reviewer'};
 assert.equal(storeReviewSubmission(reviews,designs,draft.id,[],editor).status,'SUBMITTED');
 assert.throws(()=>storeReviewSubmission(reviews,designs,draft.id,[],editor));
 assert.throws(()=>storeReviewDecision(reviews,designs,draft.id,[],{id:'alice',role:'reviewer'},'APPROVED'));
 assert.equal(storeReviewDecision(reviews,designs,draft.id,[],reviewer,'APPROVED').publication_authorized,false);
 assert.throws(()=>storeReviewDecision(reviews,designs,draft.id,[],reviewer,'CHANGES_REQUESTED'));
 assert.equal(readStoredReview(reviews,draft.id).status,'APPROVED');
 assert.throws(()=>readStoredReview(reviews,'../invalid'));
 assert.equal(fs.readdirSync(reviews).length,2);
}finally{fs.rmSync(root,{recursive:true,force:true});}
console.log('CMS review store PASS');
