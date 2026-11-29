import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {defaultInstitutionContent,requireInstitutionContent,applyInstitutionContent} from './public-institution-content.mjs';
assert.deepEqual(requireInstitutionContent(defaultInstitutionContent),defaultInstitutionContent);
const copy=structuredClone(defaultInstitutionContent);
copy.fr.title='Vision & innovation $&';
copy.en.title='Vision & innovation $1';
copy.fr.mission='Accompagner la transformation numérique.';
copy.en.mission='Support digital transformation.';
for(const bad of [null,{}, {fr:copy.fr},{...copy,extra:1},{...copy,fr:{...copy.fr,mission:'<script>alert(1)</script>'}},{...copy,en:{...copy.en,mission:'x'.repeat(281)}},{...copy,en:{...copy.en,tag:'\u202eabc'}},{...copy,fr:{...copy.fr,legalStatus:'SARL'}}])assert.throws(()=>requireInstitutionContent(bad));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-institution-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{institutionContent:defaultInstitutionContent}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{institutionContent:copy}),120);
 const block=html=>html.match(/<div class="corporate-institution">[\s\S]*?(?=<div class="corporate-leadership")/)[0];
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const a=fs.readFileSync(path.join(normal,name),'utf8'),b=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(a,fs.readFileSync(path.join(original,name),'utf8'));
  if(!['index.html','en.html'].includes(name)){assert.equal(a,b);continue;}
  const lang=name==='index.html'?'fr':'en';
  assert.equal(b,applyInstitutionContent(a,copy,lang));
  assert.equal(a.replace(block(a),''),b.replace(block(b),''));
  assert.deepEqual([...a.matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[...b.matchAll(/href="([^"]+)"/g)].map(m=>m[1]));
  assert(block(b).includes(lang==='fr'?'Vision &amp; innovation $&amp;':'Vision &amp; innovation $1'));
  assert(block(b).includes(copy[lang].mission));
  assert.throws(()=>applyInstitutionContent(a.replace('class="corporate-institution"','class="invalid"'),copy,lang));
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{institutionContent:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public institutional editorial PASS');
