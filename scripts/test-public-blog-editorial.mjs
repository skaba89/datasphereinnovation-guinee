import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {posts} from './blog-content.mjs';
import {blogEditorialSlugs,requireBlogEditorial} from './public-blog-editorial.mjs';
assert.equal(blogEditorialSlugs.length,4);
const copy=Object.fromEntries(['fr','en'].map(lang=>[lang,Object.fromEntries(posts.map(p=>[p.slug,{title:'Title '+lang+' '+p.slug+' & $&',description:'Description '+lang+' '+p.slug+' & $1',sections:p[lang].sections.map((_,i)=>['Heading '+i+' '+p.slug,'Copy '+lang+' '+p.slug+' '+i])}]))]));
const id=blogEditorialSlugs[0];
for(const bad of [null,{}, {fr:{}},{...copy,fr:{unknown:copy.fr[id]}},{...copy,fr:{[id]:{...copy.fr[id],title:'<script>alert(1)</script>'}}},{...copy,en:{[id]:{...copy.en[id],sections:[]}}},{...copy,en:{[id]:{...copy.en[id],author:'Other'}}}])assert.throws(()=>requireBlogEditorial(bad));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-blog-editorial-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{blogEditorial:{fr:{},en:{}}}),120);
 assert.equal(build(changed,'contact@dsig-consulting.com',{blogEditorial:copy}),120);
 const affected=new Map(posts.flatMap(p=>[['blog-'+p.slug+'.html',['fr',p.slug]],['blog-en-'+p.slug+'.html',['en',p.slug]]]));
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css'))){
  const a=fs.readFileSync(path.join(normal,name),'utf8'),b=fs.readFileSync(path.join(changed,name),'utf8');
  assert.equal(a,fs.readFileSync(path.join(original,name),'utf8'));
  if(!affected.has(name)&&!['blog.html','blog-en.html'].includes(name)){assert.equal(a,b);continue;}
  assert.deepEqual([...a.matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[...b.matchAll(/href="([^"]+)"/g)].map(m=>m[1]));
  if(affected.has(name)){
   const [lang,slug]=affected.get(name),v=copy[lang][slug];
   const title='Title '+lang+' '+slug+' &amp; $&amp;';
   assert(b.includes('<h1>'+title+'</h1>'),name);
   assert(b.includes('<title>'+title+' | DSIG</title>'),name);
   const graph=JSON.parse(b.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)[1])['@graph'];
   const article=graph.find(x=>x['@type']==='BlogPosting');
   assert.equal(article.headline,v.title);assert.equal(article.description,v.description);
   assert.equal(article.author['@id'],graph.find(x=>x['@type']==='Organization')['@id']);
   for(const [heading,text] of v.sections){assert(b.includes(heading));assert(b.includes(text));}
  }else{
   const lang=name==='blog.html'?'fr':'en';
   for(const slug of blogEditorialSlugs)assert(b.includes('Title '+lang+' '+slug+' &amp; $&amp;'),slug);
  }
 }
 assert.deepEqual(fs.readFileSync(path.join(normal,'sitemap.xml')),fs.readFileSync(path.join(changed,'sitemap.xml')));
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{blogEditorial:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public blog editorial PASS');
