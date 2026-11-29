// Private unified export; reuse the already qualified individual renderers.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {approvedContact} from './legal-content.mjs';
import {listMedia} from './public-media-store.mjs';
import {verifyDesignDraft} from './public-design-draft.mjs';
import {previewHero} from './public-hero-preview.mjs';
import {previewSectors} from './public-sector-preview.mjs';
import {previewExpertise} from './public-expertise-preview.mjs';
import {previewSolutions} from './public-solution-preview.mjs';
export function previewDesign(root,processed,draft,out){
 const verified=verifyDesignDraft(draft,listMedia(root));
 const options=verified.theme?{customPalette:verified.theme.colors}:{};
 if(verified.schema_version>=2)options.typography=verified.typography;
 if(verified.schema_version>=3)options.spacing=verified.spacing;
 if(verified.schema_version>=4)options.homeOrder=verified.homeOrder;
 if(verified.schema_version>=5){options.navigationOrder=verified.navigationOrder;options.submenuOrder=verified.submenuOrder;}
 if(verified.schema_version===6)Object.assign(options,verified.editorial);
 const parent=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-design-'));
 const base=path.join(parent,'base');
 try{
  const count=build(base,approvedContact,options);
  const groups=[['hero',previewHero],['sector',previewSectors],['expertise',previewExpertise],['solution',previewSolutions]];
  const evidence=[],pages=new Set();
  for(const [kind,render] of groups){
   const entries=verified.media.filter(m=>kind==='hero'?m.slot==='home-hero':m.slot.startsWith(kind+'-')).map(({slot,mediaId})=>({slot,mediaId}));
   if(!entries.length)continue;
   const dir=path.join(parent,kind);
   const report=kind==='hero'?render(root,path.join(processed,entries[0].mediaId),entries[0].mediaId,dir,options):render(root,processed,entries,dir,options);
   const assignments=kind==='hero'?[{...report.assignment,asset:report.asset,sha256:report.sha256}]:report.assignments;
   const affected=new Set(assignments.flatMap(a=>a.pages));
   for(const name of affected){
    if(pages.has(name))throw Error('Overlapping preview pages');
    pages.add(name);
    fs.copyFileSync(path.join(dir,name),path.join(base,name));
   }
   for(const name of new Set(assignments.map(a=>a.asset)))fs.copyFileSync(path.join(dir,name),path.join(base,name),fs.constants.COPYFILE_EXCL);
   if(kind!=='hero')fs.copyFileSync(path.join(dir,'preview-'+kind+'.css'),path.join(base,'preview-'+kind+'.css'),fs.constants.COPYFILE_EXCL);
   evidence.push(...assignments);
  }
  for(const name of fs.readdirSync(base).filter(n=>n.endsWith('.html'))){
   const file=path.join(base,name);
   fs.writeFileSync(file,fs.readFileSync(file,'utf8').replace(/<meta name="robots"[^>]*>/g,'').replace('</head>','<meta name="robots" content="noindex,nofollow"></head>'));
  }
  fs.writeFileSync(path.join(base,'robots.txt'),'User-agent: *\nDisallow: /\n');
  const report={design_id:verified.id,status:'DRAFT',publication_authorized:false,human_review:'PENDING',rights_review:'PENDING',generated_indexable_routes:count,affected_pages:pages.size,theme:verified.theme?.id??null,assignments:evidence};
  if(verified.schema_version>=2)report.typography=verified.typography;
 if(verified.schema_version>=3)report.spacing=verified.spacing;
 if(verified.schema_version>=4)report.homeOrder=verified.homeOrder;
 if(verified.schema_version>=5){report.navigationOrder=verified.navigationOrder;report.submenuOrder=verified.submenuOrder;}
 if(verified.schema_version===6)report.editorial=verified.editorial;
 fs.writeFileSync(path.join(base,'preview-design-report.json'),JSON.stringify(report,null,2)+'\n');
  fs.mkdirSync(out,{mode:0o700});
  try{for(const name of fs.readdirSync(base))fs.cpSync(path.join(base,name),path.join(out,name),{recursive:true,errorOnExist:true,force:false});}
  catch(error){fs.rmSync(out,{recursive:true,force:true});throw error;}
  return report;
 }finally{fs.rmSync(parent,{recursive:true,force:true});}
}
