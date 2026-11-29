import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {designFromConfig} from './public-design-config.mjs';
import {saveDesign} from './public-design-store.mjs';
import {prepareRestoreConfig} from './public-design-restore-config.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-restore-config-'));
try{
 const make=title=>designFromConfig({colors:null,assignments:[],editorial:{seoEditorial:{'/':{title}}}},[]);
 const a=make('Current'),b=make('Target'),legacy=designFromConfig({colors:null,assignments:[]},[]);
 for(const d of [a,b,legacy])saveDesign(root,d,[]);
 const snapshot=()=>fs.readdirSync(root).sort().map(n=>[n,fs.readFileSync(path.join(root,n),'utf8')]);
 const before=snapshot(),result=prepareRestoreConfig(root,a.id,b.id,[]);
 assert.equal(designFromConfig(result.config,[]).id,b.id);
 assert.equal(result.publication_authorized,false);
 assert.equal(result.plan.requires_human_review,true);
 assert.throws(()=>prepareRestoreConfig(root,a.id,legacy.id,[]));
 assert.throws(()=>prepareRestoreConfig(root,a.id,'../invalid',[]));
 assert.deepEqual(snapshot(),before);
}finally{fs.rmSync(root,{recursive:true,force:true});}
console.log('Restore config PASS');
