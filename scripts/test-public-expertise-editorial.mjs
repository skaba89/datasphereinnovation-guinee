import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {mediaSlots} from './public-media-slots.mjs';
import {requireExpertiseEditorial} from './public-expertise-editorial.mjs';
const slugs=Object.keys(mediaSlots).filter(k=>k.startsWith('expertise-')).map(k=>k.slice(10));
assert.equal(slugs.length,29);
const copy=Object.fromEntries(['fr','en'].map(lang=>[lang,Object.fromEntries(slugs.map(slug=>[slug,{description:'Description '+lang+' '+slug+' & $&',benefit:'Benefit '+lang+' '+slug,scope:'Scope '+lang+' '+slug,deliverables:'Deliverables '+lang+' '+slug}]))]));
const id=slugs[0];
for(const bad of [null,{}, {fr:{}},{...copy,fr:{unknown:copy.fr[id]}},{...copy,fr:{[id]:{...copy.fr[id],description:'<script>alert(1)</script>'}}},{...copy,en:{[id]:{...copy.en[id],scope:'x'.repeat(501)}}}])assert.throws(()=>requireExpertiseEditorial(bad,slugs));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-expertise-editorial-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{expertiseEditorial:{fr:{},en:{}}}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{expertiseEditorial:copy}),120);
 const affected=new Map(slugs.flatMap(slug=>[['expertise-'+slug+'.html',['fr',slug]],['expertise-en-'+slug+'.html',['en',slug]]]));
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const a=fs.readFileSync(path.join(normal,name),'utf8'),b=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(a,fs.readFileSync(path.join(original,name),'utf8'));
  if(!affected.has(name)&&!['index.html','en.html'].includes(name)){assert.equal(a,b);continue;}
  assert.deepEqual([...a.matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[...b.matchAll(/href="([^"]+)"/g)].map(m=>m[1]));
  assert.deepEqual(a.match(/<h1\b[^>]*>[\s\S]*?<\/h1>/g),b.match(/<h1\b[^>]*>[\s\S]*?<\/h1>/g));
  if(affected.has(name)){
   const [lang,slug]=affected.get(name),v=copy[lang][slug];
   assert(b.includes('Description '+lang+' '+slug+' &amp; $&amp;'),name);
   for(const k of ['benefit','scope','deliverables'])assert(b.includes(v[k]),name+' '+k);
  }else{
   const lang=name==='index.html'?'fr':'en';
   for(const slug of slugs)assert(b.includes('Description '+lang+' '+slug+' &amp; $&amp;'),slug);
  }
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{expertiseEditorial:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public expertise editorial PASS');
