import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {offerEditorialSlugs,requireOfferEditorial} from './public-offer-editorial.mjs';
const copy=Object.fromEntries(['fr','en'].map(lang=>[lang,Object.fromEntries(offerEditorialSlugs.map(slug=>[slug,{description:'Description '+lang+' '+slug+' & test',deliverables:'Deliverables '+lang+' '+slug,examples:['Example one','Example two','Example three']}]))]));
for(const bad of [null,{}, {fr:{}},{...copy,fr:{unknown:copy.fr.regie}},{...copy,fr:{regie:{...copy.fr.regie,description:'<script>alert(1)</script>'}}},{...copy,en:{regie:{...copy.en.regie,examples:['one']}}},{...copy,en:{regie:{...copy.en.regie,deliverables:'x'.repeat(401)}}}])assert.throws(()=>requireOfferEditorial(bad));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-offer-editorial-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{offerEditorial:{fr:{},en:{}}}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{offerEditorial:copy}),120);
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const a=fs.readFileSync(path.join(normal,name),'utf8'),b=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(a,fs.readFileSync(path.join(original,name),'utf8'));
  if(!/^(offres|offers)(-|\.html)/.test(name)){assert.equal(a,b);continue;}
  assert.deepEqual([...a.matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[...b.matchAll(/href="([^"]+)"/g)].map(m=>m[1]));
  assert.deepEqual(a.match(/<h1>[^<]*<\/h1>/g),b.match(/<h1>[^<]*<\/h1>/g));
  const lang=name.startsWith('offres')?'fr':'en';
  const slug=name.replace(/^(offres|offers)-?/,'').replace(/\.html$/,'');
  for(const id of slug?[slug]:offerEditorialSlugs)assert(b.includes('Description '+lang+' '+id+' &amp; test'));
  if(slug){assert(b.includes(copy[lang][slug].deliverables));assert(b.includes('<li>Example three</li>'));}
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{offerEditorial:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public offer editorial PASS');
