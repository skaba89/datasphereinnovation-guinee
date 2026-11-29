import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {defaultLeadershipContent,requireLeadershipContent,applyLeadershipContent} from './public-leadership-content.mjs';
const copy=structuredClone(defaultLeadershipContent);
copy.fr.title='Direction & gouvernance $&';
copy.en.title='Leadership & governance $1';
copy.fr.moussaBio='Biographie fictive de test.';
copy.en.moussaBio='Synthetic test biography.';
copy.fr.sekounaBio='Texte de test pour la seconde carte.';
copy.en.sekounaBio='Test text for the second card.';
for(const bad of [null,{}, {fr:copy.fr},{...copy,fr:{...copy.fr,name:'Other'}},{...copy,en:{...copy.en,moussaBio:''}},{...copy,fr:{...copy.fr,moussaBio:'<script>alert(1)</script>'}},{...copy,en:{...copy.en,sekounaBio:'x'.repeat(401)}}])assert.throws(()=>requireLeadershipContent(bad));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-leadership-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{leadershipContent:defaultLeadershipContent}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{leadershipContent:copy}),120);
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const a=fs.readFileSync(path.join(normal,name),'utf8'),b=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(a,fs.readFileSync(path.join(original,name),'utf8'));
  if(!['index.html','en.html'].includes(name)){assert.equal(a,b);continue;}
  const lang=name==='index.html'?'fr':'en';
  assert.equal(b,applyLeadershipContent(a,copy,lang));
  assert.equal((b.match(/class="public-leadership-bio"/g)||[]).length,2);
  for(const key of ['moussaBio','sekounaBio'])assert(b.includes(copy[lang][key]));
  const identities=html=>[...html.matchAll(/<h4>(Moussa KABA|Sekouna KABA)<\/h4><p>[^<]*<\/p>/g)].map(m=>m[0]);
  assert.equal(identities(a).length,2);assert.deepEqual(identities(a),identities(b));
  assert.deepEqual([...a.matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[...b.matchAll(/href="([^"]+)"/g)].map(m=>m[1]));
  assert.throws(()=>applyLeadershipContent(a.replace('Moussa KABA','Unknown'),copy,lang));
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{leadershipContent:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public leadership editorial PASS');
