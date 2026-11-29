import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {homeEditorialSections,requireHomeEditorial,applyHomeEditorial} from './public-home-editorial.mjs';
const copy={fr:Object.fromEntries(homeEditorialSections.map(id=>[id,{tag:'DSIG & '+id,title:'Titre '+id+' $&',description:'Description personnalisée '+id}])),en:Object.fromEntries(homeEditorialSections.map(id=>[id,{tag:'DSIG & '+id,title:'Title '+id+' $1',description:'Custom description '+id}]))};
for(const bad of [null,{}, {fr:{}}, {...copy,fr:{contact:copy.fr.offres}}, {...copy,fr:{offres:{...copy.fr.offres,title:'<script>alert(1)</script>'}}},{...copy,en:{services:{...copy.en.services,description:'x'.repeat(281)}}}])assert.throws(()=>requireHomeEditorial(bad));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-home-editorial-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{homeEditorial:{fr:{},en:{}}}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{homeEditorial:copy}),120);
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const a=fs.readFileSync(path.join(normal,name),'utf8'),b=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(a,fs.readFileSync(path.join(original,name),'utf8'));
  if(!['index.html','en.html'].includes(name)){assert.equal(a,b);continue;}
  const lang=name==='index.html'?'fr':'en';
  assert.equal(b,applyHomeEditorial(a,copy,lang));
  assert.deepEqual([...a.matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[...b.matchAll(/href="([^"]+)"/g)].map(m=>m[1]));
  for(const id of homeEditorialSections)assert(b.includes(lang==='fr'?'Titre '+id+' $&amp;':'Title '+id+' $1'));
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{homeEditorial:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public homepage editorial PASS');
