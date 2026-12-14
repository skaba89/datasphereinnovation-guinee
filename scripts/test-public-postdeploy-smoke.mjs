import assert from 'node:assert/strict';
import {test} from 'node:test';
import fs from 'node:fs';
import {inspectPublic,routes,securityHeaders} from './public-postdeploy-smoke.mjs';
const canonical='<link rel="canonical" href="https://dsig-consulting.com/">';
const good=Object.fromEntries(securityHeaders);
const site=(headers=good,html=canonical)=>async url=>{
 const [route,status,location]=routes.find(x=>x[0]===new URL(url).pathname);
 return route==='/'?new Response(html,{status,headers}):new Response(null,{status,headers:location?{location}:{}});
};
const failed=r=>r.checks.filter(x=>!x.pass).map(x=>x.check??x.route);
test('exact routes and expected statuses, no admission',async()=>{
 const seen=[];
 const r=await inspectPublic(async(url,options)=>{
  const u=new URL(url);assert.equal(u.origin,'https://dsig-consulting.com');assert.equal(options.redirect,'manual');seen.push(u.pathname);
  return site()(url);
 });
 assert.deepEqual(seen,routes.map(x=>x[0]));assert.equal(r.status,'PASS');assert.equal(r.production_authorized,false);assert.equal(r.revision_verified,false);
});
test('redirect, unexpected blog and network failures block smoke',async()=>{
 const r=await inspectPublic(async(url)=>{
  const p=new URL(url).pathname;
  if(p==='/healthz')throw Error('synthetic');
  return new Response(null,{status:p==='/'?302:200});
 });
 assert.equal(r.status,'FAIL');assert.equal(r.checks.find(x=>x.route==='/healthz').status,null);assert.equal(r.checks.find(x=>x.route==='/blog.html').pass,false);assert.equal(r.checks.find(x=>x.route==='/').pass,false);
});
test('a blog redirect to the wrong page blocks smoke',async()=>{
 const r=await inspectPublic(async(url)=>{
  return new URL(url).pathname==='/blog.html'?new Response(null,{status:301,headers:{location:'/en.html'}}):site()(url);
 });
 assert.equal(r.status,'FAIL');assert.deepEqual(failed(r),['/blog.html']);
});
test('a missing or weakened security header, or a form, blocks smoke',async()=>{
 for(const [name] of securityHeaders){
  const headers={...good};delete headers[name];
  assert.deepEqual(failed(await inspectPublic(site(headers))),[name]);
 }
 assert.deepEqual(failed(await inspectPublic(site({...good,'content-security-policy':"default-src *"}))),['content-security-policy']);
 for(const html of [canonical+'<form>',canonical+'<input name="a">','<p>other site</p>'])assert.deepEqual(failed(await inspectPublic(site(good,html))),['home page without form']);
});
test('expected headers are the ones configured in Caddy',()=>{
 const caddy=fs.readFileSync('deploy/public/Caddyfile','utf8').split('\n').map(l=>l.trim().toLowerCase());
 for(const [name,value] of securityHeaders)assert(caddy.some(l=>l.startsWith(name+' ')&&l.includes(value.toLowerCase())),name);
});
