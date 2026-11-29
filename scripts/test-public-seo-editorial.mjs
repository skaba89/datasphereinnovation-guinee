import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-seo-editorial-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 const sitemap=fs.readFileSync(path.join(normal,'sitemap.xml'),'utf8');
 const routes=[...sitemap.matchAll(/<loc>https:\/\/dsig-consulting\.com([^<]+)<\/loc>/g)].map(m=>m[1]);
 assert.equal(routes.length,120);
 const copy=Object.fromEntries(routes.map((route,i)=>[route,{title:'SEO title '+i+' & $&',description:'SEO description '+i,shareTitle:'Share title '+i,shareDescription:'Share description '+i}]));
 assert.equal(build(original,'contact@dsig-consulting.com',{seoEditorial:{}}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{seoEditorial:copy}),120);
 const files=new Map(routes.map(r=>[r==='/'?'index.html':r.slice(1),r]));
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const a=fs.readFileSync(path.join(normal,name),'utf8'),b=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(a,fs.readFileSync(path.join(original,name),'utf8'));
  if(!files.has(name)){assert.equal(a,b);continue;}
  const v=copy[files.get(name)];
  assert(b.includes('<title>'+v.title.replaceAll('&','&amp;')+'</title>'),name);
  assert(b.includes('<meta name="description" content="'+v.description+'">'),name);
  assert(b.includes('<meta property="og:title" content="'+v.shareTitle+'">'),name);
  assert(b.includes('<meta property="og:description" content="'+v.shareDescription+'">'),name);
  assert.equal(a.slice(a.indexOf('<body')),b.slice(b.indexOf('<body')),name);
  assert.deepEqual(a.match(/<link rel="(?:canonical|alternate)"[^>]*>/g),b.match(/<link rel="(?:canonical|alternate)"[^>]*>/g));
  assert.equal(a.match(/<meta name="robots"[^>]*>/)[0],b.match(/<meta name="robots"[^>]*>/)[0]);
  const graph=h=>JSON.parse(h.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)[1])['@graph'];
  const old=graph(a),next=graph(b);
  const page=old.find(x=>x['@type']==='WebPage');page.name=v.title;page.description=v.description;
  assert.deepEqual(next,old);
 }
 assert.equal(sitemap,fs.readFileSync(path.join(changed,'sitemap.xml'),'utf8'));
 assert.equal(fs.readFileSync(path.join(normal,'robots.txt'),'utf8'),fs.readFileSync(path.join(changed,'robots.txt'),'utf8'));
 const partial=path.join(tmp,'partial');
 build(partial,'contact@dsig-consulting.com',{seoEditorial:{'/':{title:'New title'}}});
 assert(fs.readFileSync(path.join(partial,'index.html'),'utf8').includes('<meta property="og:title" content="New title">'));
 for(const [i,bad] of [null,{'/unknown.html':{title:'X'}},{'/mentions-legales.html':{title:'X'}},{'/':{robots:'noindex'}},{'/':{title:'<script>'}},{'/':{description:'x'.repeat(321)}},{'/':{}}].entries()){
  const dest=path.join(tmp,'bad-'+i);
  assert.throws(()=>build(dest,'contact@dsig-consulting.com',{seoEditorial:bad}));assert(!fs.existsSync(dest));
 }
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public SEO editorial PASS');
