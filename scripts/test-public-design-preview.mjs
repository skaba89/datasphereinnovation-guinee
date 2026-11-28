import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {importProcessedMedia} from './public-media-pipeline.mjs';
import {listMedia} from './public-media-store.mjs';
import {createThemeDraft} from './public-theme-drafts.mjs';
import {createDesignDraft} from './public-design-draft.mjs';
import {previewDesign} from './public-design-preview.mjs';
import {previewConfig} from './public-design-config-preview.mjs';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-design-test-'));
try{
 const root=path.join(tmp,'store'),processed=path.join(tmp,'processed'),out=path.join(tmp,'preview');
 fs.mkdirSync(processed);
 const assignments=[];
 for(const [slot,kind,color] of [['home-hero','hero','navy'],['sector-mines','sector','green'],['expertise-data-engineering','photo','red'],['solution-mines','illustration','orange']]){
  const src=path.join(tmp,kind+'.png');
  assert.equal(spawnSync('python3',['-c','from PIL import Image;import sys;Image.new("RGB",(640,480),sys.argv[2]).save(sys.argv[1])',src,color]).status,0);
  const item={id:kind,kind,sourceUrl:'https://example.com/test.png',rights:'owned',altFr:'Test '+kind,altEn:'Test '+kind,sha256:createHash('sha256').update(fs.readFileSync(src)).digest('hex')};
  importProcessedMedia(root,item,src,path.join(processed,kind));assignments.push({slot,mediaId:kind});
 }
 const theme=createThemeDraft({night:'#102C26',primary:'#245B43',accent:'#006E69',gold:'#C6A467',surface:'#F1F6F2'});
 const draft=createDesignDraft(theme,assignments,listMedia(root));
 const report=previewDesign(root,processed,draft,out);
 assert.equal(report.affected_pages,8);
 assert.equal(report.assignments.length,4);
 assert.equal(report.publication_authorized,false);
 for(const a of report.assignments)for(const name of a.pages){
  const html=fs.readFileSync(path.join(out,name),'utf8');
  assert(html.includes(a.asset));assert(html.includes('content="noindex,nofollow"'));
  const css=html.match(/href="\/?(public-[a-f0-9]+\.css)"/)?.[1];
  assert(css&&fs.readFileSync(path.join(out,css),'utf8').includes('#245B43'));
 }
 const config={colors:theme.colors,assignments};
 const fromConfig=path.join(tmp,'from-config');
 const configReport=previewConfig(root,processed,config,fromConfig);
 assert.deepEqual(configReport,report);
 assert.equal(fs.readFileSync(path.join(fromConfig,'index.html'),'utf8'),fs.readFileSync(path.join(out,'index.html'),'utf8'));
 assert.throws(()=>previewConfig(root,processed,{...config,publication_authorized:true},path.join(tmp,'bad-config')));
 assert(!fs.existsSync(path.join(tmp,'bad-config')));
 assert.throws(()=>previewConfig(root,processed,config,fromConfig));
 assert.throws(()=>previewDesign(root,processed,draft,out));
 assert.throws(()=>previewDesign(root,processed,{...draft,id:'invalid'},path.join(tmp,'invalid')));
 assert(!fs.existsSync(path.join(tmp,'invalid')));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Unified design preview PASS');
