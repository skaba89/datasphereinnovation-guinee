import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {defaultHomeOrder,requireHomeOrder,reorderHome} from './public-home-layout.mjs';
const order=['secteurs','services','offres','technologies','references','approche','apropos','carriere'];
for(const bad of [null,[],[...order.slice(0,7),'secteurs'],[...order.slice(0,7),'contact'],[...order,'unknown']])assert.throws(()=>requireHomeOrder(bad));
const incomplete=order.slice();delete incomplete[0];
assert.throws(()=>requireHomeOrder(incomplete));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-layout-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{homeOrder:defaultHomeOrder}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{homeOrder:order}),120);
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const before=fs.readFileSync(path.join(normal,name),'utf8'),after=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(before,fs.readFileSync(path.join(original,name),'utf8'));
  if(!['index.html','en.html'].includes(name)){assert.equal(before,after);continue;}
  const sections=html=>[...html.matchAll(/<section\b[^>]*>[\s\S]*?<\/section>/g)].map(m=>m[0]);
  assert.deepEqual(sections(before).sort(),sections(after).sort());
  const ids=sections(after).map(s=>s.match(/^<section\b[^>]*\bid="([^"]+)"/)?.[1]).filter(Boolean);
  assert.deepEqual(ids,['accueil',...order,'contact']);
  assert.equal(after, reorderHome(before,order));
  assert.throws(()=>reorderHome(before.replace('id="contact"','id="unknown"'),order));
  assert.equal(before.match(/<script type="application\/ld\+json">[\s\S]*?<\/script>/)[0],after.match(/<script type="application\/ld\+json">[\s\S]*?<\/script>/)[0]);
 }
 assert.equal(fs.readFileSync(path.join(normal,'sitemap.xml'),'utf8'),fs.readFileSync(path.join(changed,'sitemap.xml'),'utf8'));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{homeOrder:[]}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public homepage layout PASS');
