import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {defaultHeroContent,requireHeroContent} from './public-hero-content.mjs';
assert.deepEqual(requireHeroContent(defaultHeroContent),defaultHeroContent);
const custom=structuredClone(defaultHeroContent);
custom.fr.heading='Conseil & ingénierie $&';
custom.fr.emphasis='au service de vos projets.';
custom.en.heading='Consulting & engineering $1';
custom.en.emphasis='for your projects.';
custom.fr.action='Explorer les secteurs';
custom.en.action='Explore industries';
for(const bad of [null,{}, {fr:custom.fr},{...custom,extra:1},{...custom,fr:{...custom.fr,heading:'<script>alert(1)</script>'}},{...custom,en:{...custom.en,note:'\u202eabc'}},{...custom,fr:{...custom.fr,action:'x'.repeat(46)}},{...custom,fr:{...custom.fr,heading:'   '}}])assert.throws(()=>requireHeroContent(bad));
for(const invalid of ['\uD800','\uDC00'])assert.throws(()=>requireHeroContent({...custom,fr:{...custom.fr,note:invalid}}));
assert.doesNotThrow(()=>requireHeroContent({...custom,fr:{...custom.fr,note:'Ingénierie et données — Afrique'}}));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-editorial-'));
try{
 const normal=path.join(tmp,'normal'),explicit=path.join(tmp,'explicit'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(explicit,'contact@dsig-consulting.com',{heroContent:defaultHeroContent}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{heroContent:custom}),120);
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const a=fs.readFileSync(path.join(normal,name),'utf8'),b=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(a,fs.readFileSync(path.join(explicit,name),'utf8'));
  if(!['index.html','en.html'].includes(name)){assert.equal(a,b);continue;}
  const hero=html=>html.match(/<div class="hero-content">[\s\S]*?<\/div><div class="visual"/)[0];
  assert.equal(a.replace(hero(a),''),b.replace(hero(b),''));
  assert.equal((b.match(/<h1>/g)||[]).length,1);
  assert.deepEqual([...hero(a).matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[...hero(b).matchAll(/href="([^"]+)"/g)].map(m=>m[1]));
  assert(hero(b).includes(name==='index.html'?'Conseil &amp; ingénierie $&amp;':'Consulting &amp; engineering $1'));
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{heroContent:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public hero editorial PASS');
