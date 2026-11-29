import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createDesignDraft,verifyDesignDraft} from './public-design-draft.mjs';
import {designFromConfig} from './public-design-config.mjs';
import {saveDesign,readDesign} from './public-design-store.mjs';
import {previewConfig} from './public-design-config-preview.mjs';
import {requireEditorial,editorialRoutes} from './public-editorial-contract.mjs';
import {defaultHeroContent} from './public-hero-content.mjs';
import {defaultInstitutionContent} from './public-institution-content.mjs';
import {defaultLeadershipContent} from './public-leadership-content.mjs';
import {defaultTypography} from './public-typography.mjs';
import {defaultHomeOrder} from './public-home-layout.mjs';
import {defaultNavigationOrder} from './public-navigation.mjs';
import {defaultSubmenuOrder} from './public-submenus.mjs';
const empty={fr:{},en:{}};
const seoEditorial=Object.fromEntries(editorialRoutes.map((route,i)=>[route,{title:'SEO '+i,description:'Description '+i+' '+ 'x'.repeat(250)}]));
const editorial={heroContent:structuredClone(defaultHeroContent),homeEditorial:empty,institutionContent:defaultInstitutionContent,leadershipContent:defaultLeadershipContent,offerEditorial:empty,expertiseEditorial:empty,sectorEditorial:empty,solutionEditorial:empty,blogEditorial:empty,seoEditorial};
editorial.heroContent.fr.heading='Titre V6 de test';
editorial.heroContent.en.heading='V6 test heading';
assert.equal(editorialRoutes.length,120);
const config={colors:null,assignments:[],editorial};
const draft=designFromConfig(config,[]);
assert.equal(draft.schema_version,6);
assert.equal(draft.publication_authorized,false);
assert.deepEqual(verifyDesignDraft(draft,[]),draft);
assert.equal(designFromConfig({...config,editorial:Object.fromEntries(Object.entries(editorial).reverse())},[]).id,draft.id);
for(const bad of [null,[],{unknown:{}},{seoEditorial:{'/private.html':{title:'Private'}}},{heroContent:{}}])assert.throws(()=>requireEditorial(bad));
assert.throws(()=>verifyDesignDraft({...draft,editorial:{}},[]));
const legacy=[
 createDesignDraft(null,[],[]),
 createDesignDraft(null,[],[],defaultTypography),
 createDesignDraft(null,[],[],defaultTypography,{sectionMobile:24,sectionDesktop:40,gap:12,cardPadding:16}),
 createDesignDraft(null,[],[],defaultTypography,null,defaultHomeOrder),
 createDesignDraft(null,[],[],defaultTypography,null,defaultHomeOrder,defaultNavigationOrder,defaultSubmenuOrder)
];
for(const [i,record] of legacy.entries()){assert.equal(record.schema_version,i+1);assert.deepEqual(verifyDesignDraft(record,[]),record);}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-v6-'));
try{
 const inventory=path.join(tmp,'inventory'),processed=path.join(tmp,'processed'),store=path.join(tmp,'designs'),out=path.join(tmp,'preview');
 fs.mkdirSync(inventory,{mode:0o700});fs.mkdirSync(processed,{mode:0o700});
 assert(Buffer.byteLength(JSON.stringify(draft))>32768);
 saveDesign(store,draft,[]);assert.deepEqual(readDesign(store,draft.id,[]),draft);
 const report=previewConfig(inventory,processed,config,out);
 assert.equal(report.design_id,draft.id);assert.equal(report.generated_indexable_routes,120);
 assert.deepEqual(report.editorial,draft.editorial);assert.equal(report.publication_authorized,false);
 for(const [route,copy] of Object.entries(seoEditorial)){
  const html=fs.readFileSync(path.join(out,route==='/'?'index.html':route.slice(1)),'utf8');
  assert(html.includes('<title>'+copy.title+'</title>'),route);
  assert(html.includes('content="noindex,nofollow"'),route);
 }
 assert(fs.readFileSync(path.join(out,'index.html'),'utf8').includes('Titre V6 de test'));
 assert(fs.readFileSync(path.join(out,'en.html'),'utf8').includes('V6 test heading'));
 assert(fs.readFileSync(path.join(out,'robots.txt'),'utf8').includes('Disallow: /'));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Design V6 PASS');
