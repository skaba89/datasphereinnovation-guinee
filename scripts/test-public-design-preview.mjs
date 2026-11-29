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
import {defaultTypography} from './public-typography.mjs';
import {verifyDesignDraft} from './public-design-draft.mjs';
import {saveDesign,readDesign} from './public-design-store.mjs';
import {compareDesigns} from './public-design-library.mjs';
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
 const typography={...defaultTypography,heroDesktop:40,h1Desktop:30};
 const typed=createDesignDraft(theme,assignments,listMedia(root),typography);
 assert.equal(draft.schema_version,1);
 assert.equal(typed.schema_version,2);
 assert.notEqual(typed.id,draft.id);
 assert.deepEqual(verifyDesignDraft(draft,listMedia(root)),draft);
 assert.deepEqual(verifyDesignDraft(typed,listMedia(root)),typed);
 assert.throws(()=>verifyDesignDraft({...typed,typography:{...typography,heroDesktop:41}},listMedia(root)));
 const storage=path.join(tmp,'designs');
 saveDesign(storage,typed,listMedia(root));
 assert.deepEqual(readDesign(storage,typed.id,listMedia(root)),typed);
 assert(compareDesigns(draft,typed,listMedia(root)).typography.find(t=>t.role==='heroDesktop').changed);
 const typedOut=path.join(tmp,'typed');
 const typedReport=previewConfig(root,processed,{colors:theme.colors,assignments,typography},typedOut);
 assert.equal(typedReport.design_id,typed.id);
 assert.deepEqual(typedReport.typography,typography);
 for(const name of ['index.html','en.html','secteurs-mines.html','expertise-data-engineering.html','offres-saas.html']){
  const html=fs.readFileSync(path.join(typedOut,name),'utf8');
  const css=fs.readFileSync(path.join(typedOut,html.match(/href="\/(public-[a-f0-9]+\.css)"/)[1]),'utf8');
  assert(css.includes('clamp(24px,2.2vw,30px)'),name);
 }
 assert.throws(()=>previewConfig(root,processed,{colors:theme.colors,assignments,typography:{}},path.join(tmp,'invalid-typography')));
 assert(!fs.existsSync(path.join(tmp,'invalid-typography')));
 const spacing={sectionMobile:24,sectionDesktop:40,gap:12,cardPadding:16};
 const spaced=createDesignDraft(theme,assignments,listMedia(root),typography,spacing);
 assert.equal(spaced.schema_version,3);
 assert.notEqual(spaced.id,typed.id);
 assert.deepEqual(verifyDesignDraft(spaced,listMedia(root)),spaced);
 assert.deepEqual(verifyDesignDraft(typed,listMedia(root)),typed);
 assert.deepEqual(verifyDesignDraft(draft,listMedia(root)),draft);
 assert.throws(()=>verifyDesignDraft({...spaced,spacing:{...spacing,gap:13}},listMedia(root)));
 saveDesign(storage,spaced,listMedia(root));
 assert.deepEqual(readDesign(storage,spaced.id,listMedia(root)),spaced);
 assert(compareDesigns(typed,spaced,listMedia(root)).spacing.every(x=>x.changed));
 assert(compareDesigns(spaced,spaced,listMedia(root)).spacing.every(x=>!x.changed));
 const spacedOut=path.join(tmp,'spaced');
 const spacedReport=previewConfig(root,processed,{colors:theme.colors,assignments,typography,spacing},spacedOut);
 assert.equal(spacedReport.design_id,spaced.id);
 assert.deepEqual(spacedReport.spacing,spacing);
 for(const name of ['index.html','en.html','secteurs-mines.html','expertise-data-engineering.html','offres-saas.html']){
  const html=fs.readFileSync(path.join(spacedOut,name),'utf8');
  const css=fs.readFileSync(path.join(spacedOut,html.match(/href="\/(public-[a-f0-9]+\.css)"/)[1]),'utf8');
  assert(css.includes('padding-block:clamp(24px,5vw,40px)'),name);
  assert(css.includes('clamp(24px,2.2vw,30px)'),name);
 }
 assert.throws(()=>previewConfig(root,processed,{...config,spacing:{}},path.join(tmp,'invalid-spacing')));
 assert(!fs.existsSync(path.join(tmp,'invalid-spacing')));
 const homeOrder=['secteurs','services','offres','technologies','references','approche','apropos','carriere'];
 const layout=createDesignDraft(theme,assignments,listMedia(root),typography,spacing,homeOrder);
 assert.equal(layout.schema_version,4);
 assert.notEqual(layout.id,spaced.id);
 for(const record of [draft,typed,spaced,layout])assert.deepEqual(verifyDesignDraft(record,listMedia(root)),record);
 assert.throws(()=>verifyDesignDraft({...layout,homeOrder:[...homeOrder].reverse()},listMedia(root)));
 saveDesign(storage,layout,listMedia(root));
 assert.deepEqual(readDesign(storage,layout.id,listMedia(root)),layout);
 assert(compareDesigns(spaced,layout,listMedia(root)).homeOrder.some(x=>x.changed));
 assert(compareDesigns(layout,layout,listMedia(root)).homeOrder.every(x=>!x.changed));
 const layoutOut=path.join(tmp,'layout');
 const layoutReport=previewConfig(root,processed,{colors:theme.colors,assignments,typography,spacing,homeOrder},layoutOut);
 assert.equal(layoutReport.design_id,layout.id);
 assert.deepEqual(layoutReport.homeOrder,homeOrder);
 for(const name of ['index.html','en.html']){
  const html=fs.readFileSync(path.join(layoutOut,name),'utf8');
  const ids=[...html.matchAll(/<section\b[^>]*\bid="([^"]+)"/g)].map(m=>m[1]);
  assert.deepEqual(ids,['accueil',...homeOrder,'contact']);
  assert(html.includes(layoutReport.assignments.find(a=>a.slot==='home-hero').asset));
  assert(html.includes('content="noindex,nofollow"'));
 }
 const originalSpacing=createDesignDraft(theme,assignments,listMedia(root),undefined,undefined,homeOrder);
 assert.equal(originalSpacing.spacing,null);
 assert.deepEqual(verifyDesignDraft(originalSpacing,listMedia(root)),originalSpacing);
 assert.throws(()=>previewConfig(root,processed,{...config,homeOrder:[]},path.join(tmp,'invalid-order')));
 assert(!fs.existsSync(path.join(tmp,'invalid-order')));
 assert.throws(()=>previewDesign(root,processed,draft,out));
 assert.throws(()=>previewDesign(root,processed,{...draft,id:'invalid'},path.join(tmp,'invalid')));
 assert(!fs.existsSync(path.join(tmp,'invalid')));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Unified design preview PASS');
