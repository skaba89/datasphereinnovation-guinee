import assert from 'node:assert/strict';
import {palettes,defaultPalette,getPalette,paletteCss,applyPalette} from './public-palettes.mjs';
assert.equal(defaultPalette,'violet');
assert.equal(getPalette().night,'#350950');
assert.equal(getPalette('origine').night,'#101F36');
for(const id of Object.keys(palettes)){
 const p=getPalette(id);
 assert.equal(Object.keys(p).length,5);
 assert(Object.values(p).every(v=>/^#[0-9A-F]{6}$/.test(v)));
 assert(Object.isFrozen(p));
 assert(paletteCss(id).startsWith(':root{'));
}
for(const id of ['__proto__','constructor','unknown','</style>',null,{}])assert.throws(()=>getPalette(id));
console.log('Public palette registry PASS');

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
const sample='.x{color:#08182f;background:#F3F6FA;border:1px solid #1249a0;font-size:28px}';
assert.equal(applyPalette(sample,'corporate'),sample);
assert(applyPalette(sample).includes('color:#350950'));
assert(applyPalette(sample).includes('font-size:28px'));
assert(applyPalette(sample,'origine').includes('color:#101F36'));
// Heritage: secondary corporate tones follow the navy/teal family, with the premium finish appended once.
const tones='.y{color:#42566e;background:#102b49;border-color:#dce5ef;outline-color:#83e4d8}';
const origine=applyPalette(tones,'origine');
assert(['#4c5f70','#192d43','#dce3de','#56e2be'].every(c=>origine.includes(c)));
assert(!/#(42566e|102b49|dce5ef|83e4d8)\b/i.test(origine));
assert.equal(origine.split('article:hover').length,2);
assert(!applyPalette(tones,'violet').includes('#56e2be'));
assert(!/#(42566e|102b49|dce5ef|83e4d8|006e69)\b/i.test(applyPalette(tones+'.z{color:#006E69}','violet')),'navy or teal left in the violet identity');
assert(applyPalette(sample,'ocean').includes('color:#092638'));
assert(applyPalette(sample,'ocean').includes('font-size:28px'));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-palette-'));
try{
 const invalid=path.join(tmp,'invalid');
 assert.throws(()=>build(invalid,'contact@dsig-consulting.com',{palette:'invalid'}));
 assert(!fs.existsSync(invalid));
 for(const id of Object.keys(palettes)){
  const out=path.join(tmp,id);
  assert.equal(build(out,'contact@dsig-consulting.com',{palette:id}),120);
  for(const name of fs.readdirSync(out).filter(n=>n.endsWith('.html'))){
   const html=fs.readFileSync(path.join(out,name),'utf8');
   const link=html.match(/<link rel="stylesheet" href="\/([^"\/]+)">/);
   assert(link,name);
   const css=fs.readFileSync(path.join(out,link[1]),'utf8');
   if(id!=='corporate')assert(css.includes(paletteCss(id)),name+' missing palette');
  }
 }
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public palette export PASS');

const customTmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-custom-palette-'));
try{
 const custom={night:'#102C26',primary:'#245B43',accent:'#006E69',gold:'#C6A467',surface:'#F1F6F2'};
 const invalid=path.join(customTmp,'invalid');
 assert.throws(()=>build(invalid,'contact@dsig-consulting.com',{customPalette:{...custom,night:'#FFFFFF'}}));
 assert.throws(()=>build(invalid,'contact@dsig-consulting.com',{palette:'ocean',customPalette:custom}));
 assert(!fs.existsSync(invalid));
 const out=path.join(customTmp,'draft');
 assert.equal(build(out,'contact@dsig-consulting.com',{customPalette:custom}),120);
 for(const name of fs.readdirSync(out).filter(n=>n.endsWith('.html'))){
  const html=fs.readFileSync(path.join(out,name),'utf8');
  const link=html.match(/<link rel="stylesheet" href="\/([^"\/]+)">/);
  assert(link,name);
  const css=fs.readFileSync(path.join(out,link[1]),'utf8');
  assert(css.includes('--dsig-theme-night:#102C26'),name);
 }
}finally{fs.rmSync(customTmp,{recursive:true,force:true});}
console.log('Custom public palette export PASS');
