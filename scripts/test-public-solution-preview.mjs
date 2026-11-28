import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {importProcessedMedia} from './public-media-pipeline.mjs';
import {previewSolutions} from './public-solution-preview.mjs';
import {publicSolutionFamilies} from './public-solution-families.mjs';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-solution-preview-'));
try{
 const src=path.join(tmp,'source.png'),root=path.join(tmp,'store'),processed=path.join(tmp,'processed'),out=path.join(tmp,'preview');
 fs.mkdirSync(processed);
 assert.equal(spawnSync('python3',['-c','from PIL import Image;import sys;Image.new("RGB",(640,480),"navy").save(sys.argv[1])',src]).status,0);
 const item={id:'solution-test',kind:'illustration',sourceUrl:'https://example.com/test.png',rights:'owned',altFr:'Solution & test',altEn:'Solution test',sha256:createHash('sha256').update(fs.readFileSync(src)).digest('hex')};
 importProcessedMedia(root,item,src,path.join(processed,item.id));
 const input=publicSolutionFamilies.map(f=>({slot:'solution-'+f.sector,mediaId:item.id}));
 const result=previewSolutions(root,processed,input,out);
 assert.equal(result.publication_authorized,false);
 assert.equal(result.assignments.length,12);
 for(const [name,alt] of [['offres-saas.html','Solution &amp; test'],['offers-saas.html','Solution test']]){
  const html=fs.readFileSync(path.join(out,name),'utf8');
  assert.equal(html.split('class="preview-solution-image"').length-1,12);
  assert.equal(html.split('src="'+result.assignments[0].asset+'" alt="'+alt+'"').length-1,12);
  assert.equal(html.split('href="/preview-solution.css"').length-1,1);
  assert(html.includes('content="noindex,nofollow"'));
 }
 assert(!fs.readFileSync(path.join(out,'index.html'),'utf8').includes('class="preview-solution-image"'));
 assert.equal(fs.readdirSync(out).filter(n=>n.startsWith('preview-solution-')&&n.endsWith('.webp')).length,1);
 assert.throws(()=>previewSolutions(root,processed,input,out));
 fs.writeFileSync(path.join(processed,item.id,'image.webp'),Buffer.alloc(32));
 assert.throws(()=>previewSolutions(root,processed,input,path.join(tmp,'invalid')),/Invalid solution processing report/);
 assert(!fs.existsSync(path.join(tmp,'invalid')));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Solution image preview PASS');
