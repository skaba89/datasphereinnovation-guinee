import assert from 'node:assert/strict';
import {test} from 'node:test';
import {inspectPublic,routes} from './public-postdeploy-smoke.mjs';
test('exact routes and expected statuses, no admission',async()=>{
 const seen=[];
 const r=await inspectPublic(async(url,options)=>{
  const u=new URL(url);assert.equal(u.origin,'https://dsig-consulting.com');assert.equal(options.redirect,'manual');seen.push(u.pathname);
  return new Response(null,{status:routes.find(x=>x[0]===u.pathname)[1]});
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
