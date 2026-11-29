import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {sectorEditorialSlugs,requireSectorEditorial} from './public-sector-editorial.mjs';
assert.equal(sectorEditorialSlugs.length,18);
const copy=Object.fromEntries(['fr','en'].map(lang=>[lang,Object.fromEntries(sectorEditorialSlugs.map(slug=>[slug,{description:'Description '+lang+' '+slug+' & $&',sections:Array.from({length:5},(_,i)=>['Heading '+i+' '+slug,'Copy '+lang+' '+slug+' '+i])}]))]));
for(const bad of [null,{}, {fr:{}},{...copy,fr:{unknown:copy.fr.mines}},{...copy,fr:{mines:{...copy.fr.mines,description:'<script>alert(1)</script>'}}},{...copy,en:{mines:{...copy.en.mines,sections:[]}}}])assert.throws(()=>requireSectorEditorial(bad));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-sector-editorial-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{sectorEditorial:{fr:{},en:{}}}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{sectorEditorial:copy}),120);
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const a=fs.readFileSync(path.join(normal,name),'utf8'),b=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(a,fs.readFileSync(path.join(original,name),'utf8'));
  if(!/^(secteurs|sectors)(-|\.html)/.test(name)){assert.equal(a,b);continue;}
  assert.deepEqual([...a.matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[...b.matchAll(/href="([^"]+)"/g)].map(m=>m[1]));
  assert.deepEqual(a.match(/<h1>[^<]*<\/h1>/g),b.match(/<h1>[^<]*<\/h1>/g));
  const lang=name.startsWith('secteurs')?'fr':'en';
  const slug=name.replace(/^(secteurs|sectors)-?/,'').replace(/\.html$/,'');
  for(const id of slug?[slug]:sectorEditorialSlugs)assert(b.includes('Description '+lang+' '+id+' &amp; $&amp;'),name+' '+id);
  if(slug)for(const [heading,text] of copy[lang][slug].sections){assert(b.includes(heading));assert(b.includes(text));}
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{sectorEditorial:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public sector editorial PASS');
