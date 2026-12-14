// V363 and V364 design: same addresses, same search data, same legal texts, no dead link, no third party, no form when published.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {gzipSync} from 'node:zlib';
import {build} from './build-public-site.mjs';
import {approvedContact} from './legal-content.mjs';
import {texts} from './public-premium.mjs';
import {expertisePhoto,licences,offerPhoto,photos,sectorPhoto} from './public-photos.mjs';

const root=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-premium-test-'));
try{
 const before=path.join(root,'before'),after=path.join(root,'after'),options={publishBlog:false,signature:true};
 build(before,approvedContact,options);build(after,approvedContact,{...options,design:true});
 assert.throws(()=>build(path.join(root,'refused'),approvedContact,{publishBlog:false,design:true}),/requires the institutional home page/);
 const read=(dir,name)=>fs.readFileSync(path.join(dir,name),'utf8'),pages=dir=>fs.readdirSync(dir).filter(f=>f.endsWith('.html')).sort();
 const names=pages(before);
 assert.deepEqual(pages(after),[...names,'404.html','credits-photos.html'].sort());
 for(const file of ['sitemap.xml','robots.txt'])assert.equal(read(after,file),read(before,file),file);
 assert(!/404|credits/.test(read(after,'sitemap.xml')));
 const files=new Set(fs.readdirSync(after,{recursive:true}).map(f=>'/'+f.split(path.sep).join('/'))),ids=new Map(),sheets=new Set(),titles=new Map();
 const idsOf=html=>[...html.matchAll(/ id="([^"]+)"/g)].map(m=>m[1]);
 for(const name of pages(after))ids.set('/'+name,new Set(idsOf(read(after,name))));
 for(const name of pages(after)){
  const html=read(after,name),size=gzipSync(html).length,isHome=name==='index.html'||name==='en.html';
  assert(size<=(isHome?14:12)*1024,name+' HTML budget: '+size);
  assert.equal((html.match(/<h1[ >]/g)??[]).length,1,name+': one h1');assert.equal((html.match(/<main /g)??[]).length,1,name+': one main');
  const list=idsOf(html);assert.equal(new Set(list).size,list.length,name+': duplicate id');
  assert(!/ style="|<style|<script>|javascript:/.test(html),name+': refused by the website policy');
  assert(!/<(?:form|input|textarea|select)\b/.test(html),name+': no form may be published');
  assert(!/(?:src|href)="(?:https?:)?\/\/(?!dsig-consulting\.com)/.test(html.replace(/<main id="main" tabindex="-1" class="in credits"[\s\S]*?<\/main>/,'').replace(/<main class="policy"[\s\S]*?<\/main>/,'')),name+': third party');
  for(const [,sheet] of html.matchAll(/<link rel="stylesheet" href="([^"]+)"/g)){sheets.add(sheet);assert(files.has(sheet),sheet);}
  for(const [,set] of html.matchAll(/ srcset="([^"]+)"/g))for(const part of set.split(','))assert(files.has(part.trim().split(' ')[0]),name+': missing photograph '+part);
  for(const [,url] of html.matchAll(/(?:href|src)="([^"]+)"/g)){
   if(/^(?:mailto:|https:)/.test(url))continue;
   const [file,anchor]=url.split('#'),target=file===''?'/'+name:file==='/'?'/index.html':file.startsWith('/')?file:'/'+file;
   assert(files.has(target),name+': dead link '+url);
   if(anchor)assert(ids.get(target)?.has(anchor),name+': dead anchor '+url);
  }
  assert(html.includes('href="/credits-photos.html"'),name+': photo credits');
  if(name==='credits-photos.html'){assert(html.includes('noindex'));for(const [photo,[,author,licence,,page]] of Object.entries(photos)){assert(licences[licence],photo);assert(html.includes('/photo-'+photo+'-800.webp')&&html.includes(author)&&html.includes(page),photo+': credit');}continue;}
  if(name==='404.html'){assert(html.includes('noindex')&&html.includes('href="/en.html"'));continue;}
  const old=read(before,name),pick=h=>[...h.matchAll(/<meta name="robots"[^>]*>|<link rel="(?:canonical|alternate)"[^>]*>|<meta property="og:(?:url|type|locale)"[^>]*>/g)].map(m=>m[0]);
  assert.deepEqual(pick(html),pick(old),name+': search data');
  const graph=h=>[...h.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)].map(m=>JSON.parse(m[1],(k,v)=>k==='name'||k==='description'?undefined:v));
  assert.deepEqual(graph(html),graph(old),name+': structured data');
  if(html.includes('<main class="policy"'))assert.equal(html.match(/<main[\s\S]*<\/main>/)[0],old.match(/<main[\s\S]*<\/main>/)[0],name+': legal text');
  else{const title=html.match(/<title>(.*?)<\/title>/)[1];assert(!titles.has(title),'same title: '+name+' and '+titles.get(title));titles.set(title,name);assert(title.length<=90,name);assert(html.includes('/partage.png')&&!html.includes('hero-image'),name);}
  for(const id of idsOf(old.match(/<main[\s\S]*<\/main>/)[0]))if(!['group','expertise-mark'].includes(id))assert(ids.get('/'+name).has(id),name+': lost anchor #'+id);
  const links=h=>new Set([...h.matchAll(/href="\/?([a-z0-9-]+\.html)"/g)].map(m=>m[1]));for(const link of links(old))if(link!=='index.html')assert(links(html).has(link),name+': lost link '+link);
  // Every sentence of the inner pages is still there.
  const words=h=>h.replace(/<span class="tag">0\d<\/span>/g,'').replace(/<[^>]+>/g,'\n').split('\n').map(x=>x.trim()).filter(x=>x.length>25);
  if(!isHome)for(const line of words(old.match(/<main[\s\S]*<\/main>/)[0]))assert(html.includes(line),name+': lost text "'+line+'"');
 }
 assert.equal(sheets.size,1);const css=read(after,[...sheets][0].slice(1));assert(gzipSync(css).length<=9*1024);assert(!/https?:|@import/.test(css));
 for(const [lang,name] of [['fr','index.html'],['en','en.html']]){
  const html=read(after,name);assert(html.includes('<title>'+texts[lang].title.replaceAll('&','&amp;')));
  // The order asked for: first screen, contact, the three entries, the fictitious example.
  const order=['id="accueil"','id="contact"','id="pillars-title"','id="exemple"','id="secteurs"','id="institutions"','id="services"','id="references"'].map(x=>html.indexOf(x));assert(order.every((at,i)=>at>0&&(!i||at>order[i-1])),name+': order');
  const example=html.match(/id="exemple"[\s\S]*?<\/section>/)[0];assert(!/%|€|GNF/.test(example)&&example.includes(lang==='fr'?'Exemple fictif':'Fictitious example')&&example.includes(lang==='fr'?'Longueurs fictives':'Fictitious lengths'));
  assert(html.includes(lang==='fr'?'et non des clients, partenaires ou contrats de DSIG':'not DSIG'),name+': founder notice');
  assert(!html.includes(texts[lang].company[0])&&html.includes(texts[lang].company[1]));
 }
 // Every subject has its photograph, every photograph is used, and none is heavy.
 const used=new Set(['accueil',...Object.values(sectorPhoto),...Object.values(offerPhoto),...Object.values(expertisePhoto)]);
 assert.deepEqual([...used].sort(),Object.keys(photos).sort());assert.equal(Object.keys(expertisePhoto).length,29);
 for(const name of used)for(const [width,limit] of [[1600,170],[800,60]])assert(fs.statSync(path.join(after,'photo-'+name+'-'+width+'.webp')).size<=limit*1024,name+' '+width);
}finally{fs.rmSync(root,{recursive:true,force:true});}
console.log('PASS: one design on every public page; addresses, search data, legal texts, links and wording preserved');
