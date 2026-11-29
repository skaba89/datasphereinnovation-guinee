import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {designFromConfig} from './public-design-config.mjs';
import {saveDesign} from './public-design-store.mjs';
import {compareEditorialDrafts,compareStoredEditorial} from './public-editorial-comparison.mjs';
const draft=editorial=>designFromConfig({colors:null,assignments:[],editorial},[]);
const a=draft({seoEditorial:{'/':{title:'Ancien titre',description:'Ancienne description'},'/en.html':{title:'Old title'}}});
const b=draft({seoEditorial:{'/':{title:'Nouveau titre',shareTitle:'Partage'}}});
const result=compareEditorialDrafts(a,b,[]);
assert.deepEqual(result.counts,{added:1,modified:1,removed:2});
assert.equal(result.total,4);
assert.equal(result.publication_authorized,false);
assert.equal(result.scope,'editorial_overrides');
assert.deepEqual(result.changes.find(c=>c.kind==='modified'),{engine:'seoEditorial',path:'/seoEditorial/~1/title',kind:'modified',before:'Ancien titre',after:'Nouveau titre'});
assert.equal(compareEditorialDrafts(a,a,[]).total,0);
assert.deepEqual(compareEditorialDrafts(b,a,[]).counts,{added:2,modified:1,removed:1});
assert.equal(compareEditorialDrafts(draft({}),a,[]).total,3);
assert.throws(()=>compareEditorialDrafts({...a,id:'0'.repeat(64)},b,[]));
assert.throws(()=>compareEditorialDrafts(designFromConfig({colors:null,assignments:[]},[]),b,[]));
assert.throws(()=>compareEditorialDrafts(a,{...b,publication_authorized:true},[]));
const root=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-diff-'));
try{
 saveDesign(root,a,[]);saveDesign(root,b,[]);
 assert.deepEqual(compareStoredEditorial(root,a.id,b.id,[]),result);
 assert.throws(()=>compareStoredEditorial(root,'../invalid',b.id,[]));
}finally{fs.rmSync(root,{recursive:true,force:true});}
console.log('Editorial comparison PASS');
