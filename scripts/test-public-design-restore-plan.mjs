import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {designFromConfig} from './public-design-config.mjs';
import {saveDesign} from './public-design-store.mjs';
import {planDesignRestore} from './public-design-restore-plan.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-restore-plan-'));
try{
 const draft=title=>designFromConfig({colors:null,assignments:[],editorial:{seoEditorial:{'/':{title}}}},[]);
 const a=draft('Current'),b=draft('Target');
 for(const d of [a,b])saveDesign(root,d,[]);
 const snapshot=()=>fs.readdirSync(root).sort().map(n=>[n,fs.readFileSync(path.join(root,n),'utf8')]);
 const before=snapshot(),plan=planDesignRestore(root,a.id,b.id,[]);
 assert.equal(plan.target_id,b.id);assert.equal(plan.publication_authorized,false);assert.equal(plan.requires_human_review,true);
 assert.equal(plan.editorial_changes.counts.modified,1);
 assert.equal(planDesignRestore(root,a.id,a.id,[]).no_change,true);
 assert.throws(()=>planDesignRestore(root,a.id,'../invalid',[]));
 assert.deepEqual(snapshot(),before);
}finally{fs.rmSync(root,{recursive:true,force:true});}
console.log('Restore plan PASS');
