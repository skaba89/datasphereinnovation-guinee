// V360 redesign: private, opt-in, and faithful to the addresses, search data and legal pages of the export.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {build} from './build-public-site.mjs';
import {approvedContact} from './legal-content.mjs';
import {applySignature,copy,pruneCss} from './public-signature.mjs';
import {buildPreview,serve,simulate} from './preview-public-signature.mjs';

// The form is reserved for the private preview: the published build can never include it.
assert(!/applySignature\(out,/.test(fs.readFileSync('scripts/build-public-site.mjs','utf8')));
const exports=fs.readFileSync('Dockerfile.public','utf8').split('\n').filter(l=>l.includes('build-public-site.mjs /public'));
assert.equal(exports.filter(l=>l.includes('--signature')).length,1);assert(exports.every(l=>!(l.includes('--signature')&&l.includes('--form'))));

const bundle=/^public-[a-f0-9]{16}\.css$/;
// Only rules that cannot match are removed.
assert.equal(pruneCss('a{b:c}.x,.y .z{d:e}@media(min-width:1px){.y{f:g}}.x:not(.y){h:i}.x:is(.y,.x){j:k}@font-face{l:m}',new Set(['x'])).replace(/\n/g,''),'a{b:c}.x{d:e}.x:not(.y){h:i}.x:is(.y,.x){j:k}@font-face{l:m}');
const root=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-signature-test-'));
try{
 const before=path.join(root,'before'),after=path.join(root,'after'),preview=path.join(root,'preview'),published=path.join(root,'published');
 build(before,approvedContact,{publishBlog:false});build(after,approvedContact,{publishBlog:false});build(published,approvedContact,{publishBlog:false,signature:true});
 const changed=applySignature(after,{form:true}),read=(dir,name)=>fs.readFileSync(path.join(dir,name),'utf8');
 assert.throws(()=>build(path.join(root,'refused'),approvedContact,{signature:true,form:true}),/no public contact form/);
 assert.throws(()=>applySignature(after,{form:true}),/Signature/,'applied once only');
 assert.deepEqual(fs.readdirSync(after).filter(f=>!fs.existsSync(path.join(before,f))&&!bundle.test(f)),['public-signature.js']);
 assert.deepEqual(fs.readdirSync(published).filter(f=>!fs.existsSync(path.join(before,f))&&!bundle.test(f)),[]);
 for(const name of fs.readdirSync(before).filter(f=>fs.statSync(path.join(before,f)).isFile()&&!bundle.test(f))){
  if(name!=='index.html'&&name!=='en.html')assert.equal(read(published,name),read(before,name),'published '+name);
  if(!changed.includes(name))assert.equal(read(after,name),read(before,name),name);
 }
 assert(changed.every(f=>/^(?:index|en|expertise-.+|offres-.+|offers-.+)\.html$/.test(f)));
 const seo=html=>[...html.matchAll(/<title>[\s\S]*?<\/title>|<meta [^>]*>|<link rel="(?:canonical|alternate)"[^>]*>|<script type="application\/ld\+json">[\s\S]*?<\/script>/g)].map(m=>m[0]);
 for(const name of changed)assert.deepEqual(seo(read(after,name)),seo(read(before,name)),name+': search data');
 const subjects={};
 for(const [dir,name,lang] of [[after,'index.html','fr'],[after,'en.html','en'],[published,'index.html','fr'],[published,'en.html','en']]){
  const html=read(dir,name),old=read(before,name);
  assert.deepEqual(seo(html),seo(old),name+': search data');
  const styles=[...html.matchAll(/<link rel="stylesheet" href="\/([^"]+)">/g)].map(m=>m[1]);assert.equal(styles.length,1);
  const css=read(dir,styles[0]);assert.equal(styles[0],'public-'+createHash('sha256').update(css).digest('hex').slice(0,16)+'.css');
  assert(gzipSync(css).length<=14*1024,'CSS budget: '+gzipSync(css).length);
  const ids=[...html.matchAll(/ id="([^"]+)"/g)].map(m=>m[1]);assert.equal(new Set(ids).size,ids.length,name+': duplicate id');
  for(const [,id] of old.matchAll(/ id="([^"]+)"/g))assert(ids.includes(id),name+': lost anchor #'+id);
  for(const [,id] of html.matchAll(/href="#([^"]+)"/g))assert(ids.includes(id),name+': dead anchor #'+id);
  const pages=h=>new Set([...h.matchAll(/href="\/?([a-z0-9-]+\.html)"/g)].map(m=>m[1])),kept=pages(html);
  for(const link of pages(old))assert(kept.has(link),name+': lost link '+link);
  assert.equal(html.match(/<h1>/g).length,1);assert(html.includes('<span>'+copy[lang].title[0]+'</span> <span>'+copy[lang].title[1]+'</span>'));
  assert(html.indexOf('id="contact"')<html.indexOf('class="offer-grid"')&&html.indexOf('id="contact"')<html.indexOf('corporate-pillar-grid'),name+': contact before the offers');
  assert(!/<a href="#references">(?!Parcours du fondateur|Founder’s experience)/.test(html),'founder experience shown as references');
  assert(html.includes('mailto:'+approvedContact));
  if(dir===published){
   assert(!/<(?:form|input|textarea|select)\b/i.test(html)&&!html.includes('public-signature.js')&&!html.includes('/api/'),name+': no form may be published');
   assert(new RegExp('<section class="sig-contact sig-by-mail" id="contact"[\\s\\S]*?<a class="btn" href="mailto:'+approvedContact+'\\?subject=').test(html),name+': email button');
   continue;
  }
  const form=html.match(/<form id="demande"[\s\S]*?<\/form>/)[0];
  assert.deepEqual([...form.matchAll(/<(?:input|textarea)[^>]* name="([^"]+)"/g)].map(m=>m[1]),['org','email','sujet','message','website']);
  assert(!/type="(?:file|tel)"/.test(form));assert(html.includes('mailto:'+approvedContact));
  assert(html.includes('dsig-mark.svg'));
  assert(!/<a href="#references">(?!Parcours du fondateur|Founder’s experience)/.test(html),'founder experience shown as references');
  assert(!/ style="/.test(html),'inline styles are refused by the website policy');
  subjects[lang]=JSON.parse(form.match(/data-subjects="([^"]*)"/)[1].replaceAll('&quot;','"').replaceAll('&amp;','&'));
 }
 let links=0;
 for(const name of changed.filter(n=>n!=='index.html'&&n!=='en.html'))for(const [,home,key] of read(after,name).matchAll(/href="(\/|\/en\.html)\?sujet=([^"#]+)#contact"/g)){
  links++;assert(Object.hasOwn(subjects[home==='/'?'fr':'en'],key),name+': unknown subject '+key);
 }
 assert.equal(links,70);
 assert.equal(subjects.fr['expertise-architecture-data'],'Architecture Data');

 buildPreview(preview);
 for(const name of fs.readdirSync(preview).filter(f=>f.endsWith('.html'))){const html=read(preview,name);assert(html.includes('noindex,nofollow')&&!html.includes('content="index,follow')&&html.includes('class="preview-note"'),name);}
 for(const name of ['mentions-legales.html','confidentialite.html','legal-en.html','privacy-en.html'])
  assert.equal(read(preview,name).match(/<main[\s\S]*<\/main>/)[0],read(before,name).match(/<main[\s\S]*<\/main>/)[0],name);

 // Simulated sending: fictitious addresses only, and a receipt only for a complete request.
 const good={org:'Organisation fictive',email:'nom@example.com',sujet:'Architecture Data',message:'Message fictif',website:'',language:'fr'},send=patch=>simulate(JSON.stringify({...good,...patch}));
 const ok=send({});assert.equal(ok.status,201);assert(ok.body.simulated&&ok.body.message.includes(ok.body.id));
 for(const patch of [{org:' '},{email:''},{sujet:null},{message:'x'.repeat(4001)},{website:'spam'},{email:'personne@gmail.com'},{email:'a@example.com.evil.org'},{email:approvedContact}])assert.equal(send(patch).status,400,JSON.stringify(patch).slice(0,60));
 assert.equal(simulate('not json').status,400);assert.equal(simulate('null').status,400);
 assert.equal(send({email:'panne@example.com'}).status,503);assert.equal(send({email:'limite@example.com'}).status,429);
 const source=fs.readFileSync('scripts/preview-public-signature.mjs','utf8');
 assert(!/nodemailer|smtp|resend|fetch\(|https:|appendFile|createWriteStream/i.test(source.replace(/^\/\/.*$/gm,'')),'the preview must not reach any service');

 const {server,url}=await serve(preview,{delay:0});
 try{
  const get=p=>fetch(url.slice(0,-1)+p,{redirect:'manual'});
  const moved=await get('/expertise-architecture-data?a=1');assert.equal(moved.status,301);assert.equal(moved.headers.get('location'),'/expertise-architecture-data.html?a=1');
  for(const p of ['/inconnu','/admin','/..%2f..%2fetc%2fpasswd','/api/contact'])assert.equal((await get(p)).status,404,p);
  assert.equal(server.address().address,'127.0.0.1');
 }finally{server.close();}
}finally{fs.rmSync(root,{recursive:true,force:true});}
console.log('PASS: institutional home page published without a form; private form preview; addresses, search data and legal pages preserved, sending simulated');
