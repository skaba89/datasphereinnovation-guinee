// Every blog address still online must lead to a page of the blog-free public export.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {posts} from './blog-content.mjs';
import {build} from './build-public-site.mjs';
import {publicCaddyfile} from './public-caddyfile.mjs';
import {routes} from './public-postdeploy-smoke.mjs';

const source=fs.readFileSync('deploy/public/Caddyfile','utf8');
const expected=new Map([['/blog.html','/'],['/blog-en.html','/en.html']]);
for(const post of posts){
 expected.set('/blog-'+post.slug+'.html','/expertise-'+post.expertise+'.html');
 expected.set('/blog-en-'+post.slug+'.html','/expertise-en-'+post.expertise+'.html');
}
for(const mode of ['disabled','enabled']){
 const found=[...publicCaddyfile(source,mode).matchAll(/^ *redir (\/\S+) (\S+) (\d+)$/gm)];
 assert.equal(found.length,expected.size);
 assert.deepEqual(new Map(found.map(m=>[m[1],m[2]])),expected);
 assert(found.every(m=>m[3]==='301'));
}
assert.deepEqual(new Map(routes.filter(r=>r[1]===301).map(r=>[r[0],r[2]])),expected);
// A redirect would hide a republished article.
const builds=fs.readFileSync('Dockerfile.public','utf8').split('\n').filter(l=>l.includes('build-public-site.mjs /public'));
assert(builds.length>0&&builds.every(l=>l.includes('--without-blog')));

const root=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-redirects-'));
try{
 const out=path.join(root,'public');
 build(out,'contact@dsig-consulting.com',{publishBlog:false});
 for(const [from,to] of expected){
  assert(!fs.existsSync(path.join(out,from)),from+' is still exported');
  const target=path.join(out,to==='/'?'index.html':to);
  assert(fs.existsSync(target),from+' leads to a missing page: '+to);
  const english=/^\/blog-en[.-]/.test(from);
  assert.equal(/<html[^>]*lang="en"/.test(fs.readFileSync(target,'utf8')),english,from+' changes language');
 }
}finally{fs.rmSync(root,{recursive:true,force:true});}
console.log('PASS: '+expected.size+' retired blog addresses lead to an exported page in the same language');
