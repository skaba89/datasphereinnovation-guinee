import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {solutionEditorialSlugs,requireSolutionEditorial} from './public-solution-editorial.mjs';
assert.equal(solutionEditorialSlugs.length,12);
const copy=Object.fromEntries(['fr','en'].map(lang=>[lang,Object.fromEntries(solutionEditorialSlugs.map(slug=>[slug,{audience:'Audience '+lang+' '+slug+' & $&',benefit:'Benefit '+lang+' '+slug}]))]));
for(const bad of [null,{}, {fr:{}},{...copy,fr:{unknown:copy.fr.mines}},{...copy,fr:{mines:{...copy.fr.mines,audience:'<script>alert(1)</script>'}}},{...copy,en:{mines:{...copy.en.mines,title:'Changed identity'}}},{...copy,en:{mines:{...copy.en.mines,benefit:'x'.repeat(281)}}}])assert.throws(()=>requireSolutionEditorial(bad));
for(const invalid of ['\uD800','\uDC00'])assert.throws(()=>requireSolutionEditorial({...copy,fr:{mines:{...copy.fr.mines,benefit:invalid}}}));
assert.doesNotThrow(()=>requireSolutionEditorial({...copy,fr:{mines:{...copy.fr.mines,benefit:'Équipements et suivi — Guinée'}}}));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-solution-editorial-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{solutionEditorial:{fr:{},en:{}}}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{solutionEditorial:copy}),120);
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const a=fs.readFileSync(path.join(normal,name),'utf8'),b=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(a,fs.readFileSync(path.join(original,name),'utf8'));
  if(!['offres-saas.html','offers-saas.html'].includes(name)){assert.equal(a,b);continue;}
  assert.deepEqual([...a.matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[...b.matchAll(/href="([^"]+)"/g)].map(m=>m[1]));
  assert.deepEqual(a.match(/<h[123]\b[^>]*>[\s\S]*?<\/h[123]>/g),b.match(/<h[123]\b[^>]*>[\s\S]*?<\/h[123]>/g));
  const lang=name==='offres-saas.html'?'fr':'en';
  for(const id of solutionEditorialSlugs){
   assert(b.includes('Audience '+lang+' '+id+' &amp; $&amp;'),id);
   assert(b.includes(copy[lang][id].benefit),id);
  }
  assert(b.includes(lang==='fr'?'Domaines à étudier avec vous, et non un inventaire de produits disponibles.':'Indicative areas for assessment, not a list of available products.'));
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{solutionEditorial:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public solution editorial PASS');
