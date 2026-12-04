import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {requireSpacing,spacingCss,getSpacingPreset} from './public-spacing.mjs';
import {build} from './build-public-site.mjs';
assert.equal(spacingCss(null),'');
assert.equal(getSpacingPreset('original'),null);
const custom=getSpacingPreset('compact');
assert.deepEqual(requireSpacing(custom),custom);
assert(spacingCss(custom).includes('padding-block:clamp(24px,5vw,40px)'));
for(const bad of [{},null,{...custom,gap:0},{...custom,sectionMobile:48,sectionDesktop:32},{...custom,cardPadding:'16;display:none'},{...custom,extra:1}])assert.throws(()=>requireSpacing(bad));
assert.throws(()=>getSpacingPreset('unknown'));
for(const bad of [['compact'],null,{},true,42])assert.throws(()=>getSpacingPreset(bad));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-spacing-'));
try{
 const normal=path.join(tmp,'normal'),original=path.join(tmp,'original'),changed=path.join(tmp,'changed'),bad=path.join(tmp,'bad');
 assert.equal(build(normal,'contact@dsig-consulting.com'),120);
 assert.equal(build(original,'contact@dsig-consulting.com',{spacing:null}),120);
 assert.deepEqual(fs.readdirSync(normal).sort(),fs.readdirSync(original).sort());
 for(const name of fs.readdirSync(normal).filter(n=>n.endsWith('.html')||n.endsWith('.css')))assert.deepEqual(fs.readFileSync(path.join(normal,name)),fs.readFileSync(path.join(original,name)));
 assert.equal(build(changed,'contact@dsig-consulting.com',{spacing:custom}),120);
 for(const name of ['index.html','en.html','secteurs-mines.html','expertise-data-engineering.html']){
  const html=fs.readFileSync(path.join(changed,name),'utf8');
  const css=fs.readFileSync(path.join(changed,html.match(/href="\/(public-[a-f0-9]+\.css)"/)[1]),'utf8');
  assert(css.includes('padding-block:clamp(24px,5vw,40px)'));
  assert(css.includes('--dsig-theme-night:#101F36'));
  assert(css.includes('clamp(26px,2.8vw,36px)'));
 }
 assert.throws(()=>build(bad,'contact@dsig-consulting.com',{spacing:{}}));
 assert(!fs.existsSync(bad));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public spacing PASS');
