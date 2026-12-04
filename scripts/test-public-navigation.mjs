import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {defaultNavigationOrder,requireNavigationOrder,reorderNavigation} from './public-navigation.mjs';
const order=['solutions','secteurs','expertises','offres','references','apropos','blog','carriere'];
for(const bad of [null,[],[...order.slice(0,7),'solutions'],[...order.slice(0,7),'contact'],[...order,'unknown']])assert.throws(()=>requireNavigationOrder(bad));
const sparse=order.slice();delete sparse[0];
assert.throws(()=>requireNavigationOrder(sparse));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-navigation-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{navigationOrder:defaultNavigationOrder}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{navigationOrder:order}),120);
 const tokens=html=>[...html.match(/<nav id="links"[^>]*>([\s\S]*?)<\/nav>/)[1].matchAll(/<details\b[^>]*>[\s\S]*?<\/details>|<a\b[^>]*>[\s\S]*?<\/a>/g)].map(m=>m[0]);
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const before=fs.readFileSync(path.join(normal,name),'utf8'),after=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(before,fs.readFileSync(path.join(original,name),'utf8'));
  if(!['index.html','en.html'].includes(name)){assert.equal(before,after);continue;}
  const old=tokens(before),next=tokens(after);
  assert.equal(old.length,9);
  assert.deepEqual(next,[...order.map(id=>old[defaultNavigationOrder.indexOf(id)]),old[8]]);
  assert.equal(after,reorderNavigation(before,order));
  assert.throws(()=>reorderNavigation(before.replace('id="links"','id="invalid"'),order));
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{navigationOrder:[]}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public navigation order PASS');
