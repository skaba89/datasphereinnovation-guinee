import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {importProcessedMedia} from './public-media-pipeline.mjs';
import {previewSectors} from './public-sector-preview.mjs';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-sector-preview-'));
try{
 const src=path.join(tmp,'source.png'),root=path.join(tmp,'store'),processed=path.join(tmp,'processed'),out=path.join(tmp,'preview');
 fs.mkdirSync(processed);
 assert.equal(spawnSync('python3',['-c','from PIL import Image;import sys;Image.new("RGB",(640,480),"navy").save(sys.argv[1])',src]).status,0);
 const item={id:'sector-test',kind:'sector',sourceUrl:'https://example.com/test.png',rights:'owned',altFr:'Mine & test',altEn:'Mining test',sha256:createHash('sha256').update(fs.readFileSync(src)).digest('hex')};
 importProcessedMedia(root,item,src,path.join(processed,item.id));
 const input=[{slot:'sector-mines',mediaId:item.id},{slot:'sector-banques',mediaId:item.id}];
 const result=previewSectors(root,processed,input,out);
 assert.equal(result.publication_authorized,false);
 assert.equal(result.assignments.length,2);
 for(const slug of ['mines','banques'])for(const [prefix,alt] of [['secteurs','Mine &amp; test'],['sectors','Mining test']]){
  const html=fs.readFileSync(path.join(out,prefix+'-'+slug+'.html'),'utf8');
  assert(html.includes('src="'+result.assignments[0].asset+'" alt="'+alt+'"'));
  assert(html.includes('content="noindex,nofollow"'));
 }
 assert(!fs.readFileSync(path.join(out,'index.html'),'utf8').includes('class="preview-sector-image"'));
 assert.equal(fs.readdirSync(out).filter(n=>n.startsWith('preview-sector-')&&n.endsWith('.webp')).length,1);
 assert.throws(()=>previewSectors(root,processed,input,out));
 fs.writeFileSync(path.join(processed,item.id,'image.webp'),Buffer.alloc(32));
 assert.throws(()=>previewSectors(root,processed,input,path.join(tmp,'invalid')),/Invalid sector processing report/);
 assert(!fs.existsSync(path.join(tmp,'invalid')));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Sector image preview PASS');
