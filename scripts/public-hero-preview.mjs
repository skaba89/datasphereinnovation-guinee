// Explicit local preview only. Standard production exporter remains unchanged.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {build} from './build-public-site.mjs';
import {listMedia} from './public-media-store.mjs';
import {validateMediaAssignments} from './public-media-slots.mjs';
import {readBounded} from './public-media-pipeline.mjs';
import {approvedContact} from './legal-content.mjs';
const esc=s=>s.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;').replaceAll('>','&gt;');
export function previewHero(root,processed,id,out,options={}){
 const items=listMedia(root),[assignment]=validateMediaAssignments([{slot:'home-hero',mediaId:id}],items),item=items.find(x=>x.id===id);
 const report=JSON.parse(readBounded(path.join(processed,'report.json'),8192).toString('utf8'));
 const bytes=readBounded(path.join(processed,'image.webp'),180*1024),sha=createHash('sha256').update(bytes).digest('hex');
 const entry=report.files?.find(x=>x.name==='image.webp');
 if(report.media_id!==id||report.source_sha256!==item.sha256||report.kind!=='hero'||report.status!=='DRAFT'||report.publication_authorized!==false||report.rights_review!=='PENDING'||!entry||entry.sha256!==sha||entry.bytes!==bytes.length||!Number.isInteger(entry.width)||!Number.isInteger(entry.height)||entry.width<1||entry.width>1920||entry.height<1||entry.height>1080||bytes.toString('ascii',0,4)!=='RIFF'||bytes.toString('ascii',8,12)!=='WEBP')throw Error('Invalid hero processing report');
 const count=build(out,approvedContact,options);
 const asset='preview-hero-'+sha.slice(0,16)+'.webp',marker='<img src="digital-mockup.svg" alt="" width="720" height="560" fetchpriority="high">';
 const pages=assignment.pages.map(name=>{
  let html=fs.readFileSync(path.join(out,name),'utf8');
  if(html.split(marker).length!==2)throw Error('Missing or ambiguous hero marker: '+name);
  return [name,html.replace(marker,()=>'<img src="'+asset+'" alt="'+esc(name==='en.html'?item.altEn:item.altFr)+'" width="'+entry.width+'" height="'+entry.height+'" fetchpriority="high">')];
 });
 fs.writeFileSync(path.join(out,asset),bytes,{flag:'wx'});
 for(const [name,html] of pages)fs.writeFileSync(path.join(out,name),html);
 // Prevent indexing of all HTML pages in the isolated draft, not only the home pages.
 for(const name of fs.readdirSync(out).filter(n=>n.endsWith('.html'))){
  const file=path.join(out,name),html=fs.readFileSync(file,'utf8').replace(/<meta name="robots"[^>]*>/g,'').replace('</head>','<meta name="robots" content="noindex,nofollow"></head>');
  fs.writeFileSync(file,html);
 }
 fs.writeFileSync(path.join(out,'robots.txt'),'User-agent: *\nDisallow: /\n');
 const result={publication_authorized:false,status:'DRAFT',rights_review:'PENDING',human_review:'PENDING',generated_indexable_routes:count,assignment,asset,sha256:sha};
 fs.writeFileSync(path.join(out,'preview-media-report.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 return result;
}
