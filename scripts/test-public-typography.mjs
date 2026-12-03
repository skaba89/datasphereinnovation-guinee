import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {defaultTypography,requireTypography,typographyCss} from './public-typography.mjs';
import {build} from './build-public-site.mjs';
assert.deepEqual(requireTypography(defaultTypography),defaultTypography);
assert(typographyCss().includes('clamp(26px,2.8vw,36px)'));
const custom={...defaultTypography,heroDesktop:40,h1Desktop:30};
assert(typographyCss(custom).includes('clamp(26px,2.8vw,40px)'));
for(const bad of [null,{}, {...defaultTypography,heroDesktop:90},{...defaultTypography,h4Mobile:20,h3Mobile:18},{...defaultTypography,h1Desktop:24,h1Mobile:28},{...defaultTypography,heroMobile:'26; color:red'},{...defaultTypography,extra:1}])assert.throws(()=>requireTypography(bad));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-typography-'));
try{
 const normal=path.join(tmp,'normal'),explicit=path.join(tmp,'explicit'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(explicit,'contact@dsig-consulting.com',{typography:defaultTypography}),120);
 assert.equal(fs.readFileSync(path.join(normal,'index.html'),'utf8'),fs.readFileSync(path.join(explicit,'index.html'),'utf8'));
 assert.equal(build(changed,'contact@dsig-consulting.com',{typography:custom}),120);
 for(const name of ['index.html','en.html','secteurs-mines.html','expertise-data-engineering.html']){
  const html=fs.readFileSync(path.join(changed,name),'utf8');
  const css=fs.readFileSync(path.join(changed,html.match(/href="\/(public-[a-f0-9]+\.css)"/)[1]),'utf8');
  assert(css.includes('clamp(24px,2.2vw,30px)'));
  assert(css.includes('--dsig-theme-night:#101F36'));
 }
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{typography:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public typography PASS');
