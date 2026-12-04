import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {defaultSubmenuOrder,requireSubmenuOrder,reorderSubmenus} from './public-submenus.mjs';
const order={expertises:['technology','projects','consulting'],secteurs:['institutions','operations','business']};
for(const bad of [null,{}, {...order,expertises:['technology','technology','projects']},{...order,secteurs:['institutions','operations','directory']},{...order,extra:1}])assert.throws(()=>requireSubmenuOrder(bad));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-submenus-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{submenuOrder:defaultSubmenuOrder}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{submenuOrder:order}),120);
 const groups=(html,marker)=>{const start=html.indexOf(marker),end=html.indexOf('</details>',start);return [...html.slice(start,end).matchAll(/<div><strong>[^<]+<\/strong>(?:<a href="[^"]+">[^<]+<\/a>)+<\/div>/g)].map(m=>m[0]);};
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const before=fs.readFileSync(path.join(normal,name),'utf8'),after=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(before,fs.readFileSync(path.join(original,name),'utf8'));
  if(!['index.html','en.html'].includes(name)){assert.equal(before,after);continue;}
  const a=groups(before,'<details class="corporate-mega">'),b=groups(before,'<details class="corporate-mega public-sector-mega">');
  assert.equal(a.length,3);assert.equal(b.length,4);
  assert.deepEqual(groups(after,'<details class="corporate-mega">'),[a[1],a[2],a[0]]);
  assert.deepEqual(groups(after,'<details class="corporate-mega public-sector-mega">'),[b[2],b[0],b[1],b[3]]);
  assert.equal(after,reorderSubmenus(before,order));
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{submenuOrder:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public submenu order PASS');

const sparseSubmenu=structuredClone(defaultSubmenuOrder);delete sparseSubmenu.expertises[0];
assert.throws(()=>requireSubmenuOrder(sparseSubmenu));
