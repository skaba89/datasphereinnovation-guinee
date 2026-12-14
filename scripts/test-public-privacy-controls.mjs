// Each technical statement of the privacy notice is checked against the exported website and its server
// configuration, built as in Dockerfile.public (no form, no blog). It proves nothing about legal compliance.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {approvedContact} from './legal-content.mjs';

const origin='https://dsig-consulting.com';
// Returns the list of statements contradicted by one exported file.
export function contradictions(name,text){
 const found=[],add=(label,bad)=>{if(bad)found.push(label);};
 if(name.endsWith('.html')){
  add('form',/<(?:form|input|textarea|select)\b/i.test(text));
  add('embedded third party',/<(?:iframe|object|embed)\b/i.test(text));
  for(const [tag] of text.matchAll(/<(?:script|img|source|video|audio|link)\b[^>]*>/gi)){
   if(/\brel="(?:canonical|alternate)"/i.test(tag))continue;
   for(const [,value] of tag.matchAll(/\b(?:src|srcset|href|poster)="([^"]*)"/gi))add('third-party resource',/(?:^|[\s,])(?:https?:)?\/\//i.test(value)&&!value.startsWith(origin+'/'));
  }
  add('inline script',[...text.matchAll(/<script\b([^>]*)>([^<]*)/gi)].some(([,attributes,body])=>body.trim()&&!/type="application\/ld\+json"/.test(attributes)));
 }
 if(name.endsWith('.js')){
  add('cookie or browser storage',/document\s*\.\s*cookie|localStorage|sessionStorage|indexedDB/.test(text));
  add('network request',/\bfetch\s*\(|XMLHttpRequest|sendBeacon|WebSocket|EventSource|\bimport\s*\(/.test(text));
 }
 if(name.endsWith('.css'))add('third-party resource',/(?:url\(\s*["']?|@import\s+["'])(?:https?:)?\/\//i.test(text));
 return found;
}

// The detector itself must see every case.
for(const [name,text,label] of [
 ['a.html','<form action="/x">','form'],['a.html','<iframe src="/x"></iframe>','embedded third party'],
 ['a.html','<script src="https://example.com/a.js"></script>','third-party resource'],['a.html','<img srcset="//example.com/a.png 2x">','third-party resource'],
 ['a.html','<script>track()</script>','inline script'],['a.js','document.cookie="a"','cookie or browser storage'],
 ['a.js','navigator.sendBeacon("/x")','network request'],['a.css','@import "https://example.com/a.css"','third-party resource']
])assert(contradictions(name,text).includes(label),label+' not detected in '+text);
assert.deepEqual(contradictions('a.html','<link rel="canonical" href="'+origin+'/"><script type="application/ld+json">{}</script><script defer src="icons.js"></script>'),[]);

const root=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-privacy-'));
let files=0;
try{
 const out=path.join(root,'public');
 build(out,approvedContact,{publishBlog:false,signature:true});
 const walk=dir=>fs.readdirSync(dir,{withFileTypes:true}).flatMap(e=>e.isDirectory()?walk(path.join(dir,e.name)):[path.join(dir,e.name)]);
 for(const file of walk(out).filter(f=>/\.(?:html|js|css)$/.test(f))){
  files++;
  assert.deepEqual(contradictions(file,fs.readFileSync(file,'utf8')),[],path.relative(out,file));
 }
}finally{fs.rmSync(root,{recursive:true,force:true});}

const caddy=fs.readFileSync('deploy/public/Caddyfile','utf8');
assert(!/^\s*log\b/m.test(caddy),'the notice states that visits are not logged');
assert(!/set-cookie/i.test(caddy));
assert(caddy.includes("connect-src 'none'")&&caddy.includes("default-src 'self'"));
// Absent from the image build context, present in CI.
if(fs.existsSync('Dockerfile.public'))assert(/ARG DSIG_PUBLIC_FORM=disabled/.test(fs.readFileSync('Dockerfile.public','utf8')));
console.log('PASS: privacy notice consistent with '+files+' exported files and the server configuration');
