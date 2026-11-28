import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {importProcessedMedia} from './public-media-pipeline.mjs';
import {previewHero} from './public-hero-preview.mjs';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-hero-preview-'));
try{
 const src=path.join(tmp,'source.png'),root=path.join(tmp,'store'),processed=path.join(tmp,'processed'),out=path.join(tmp,'preview');
 assert.equal(spawnSync('python3',['-c','from PIL import Image;import sys;Image.new("RGB",(640,480),"navy").save(sys.argv[1])',src]).status,0);
 const item={id:'test-hero',kind:'hero',sourceUrl:'https://example.com/test.png',rights:'owned',altFr:'Image & test',altEn:'Test image',sha256:createHash('sha256').update(fs.readFileSync(src)).digest('hex')};
 importProcessedMedia(root,item,src,processed);
 const result=previewHero(root,processed,item.id,out);
 assert.equal(result.publication_authorized,false);
 for(const [name,alt] of [['index.html','Image &amp; test'],['en.html','Test image']]){
  const html=fs.readFileSync(path.join(out,name),'utf8');
  assert(html.includes('src="'+result.asset+'" alt="'+alt+'"'));
  assert(html.includes('content="noindex,nofollow"'));
 }
 assert(fs.existsSync(path.join(out,result.asset)));
 assert(fs.readFileSync(path.join(out,'robots.txt'),'utf8').includes('Disallow: /'));
 assert.throws(()=>previewHero(root,processed,item.id,out));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Hero isolated preview PASS');
