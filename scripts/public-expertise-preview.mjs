// Local-only expertise preview, separate from the production generator.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {build} from './build-public-site.mjs';
import {listMedia} from './public-media-store.mjs';
import {validateMediaAssignments} from './public-media-slots.mjs';
import {readBounded} from './public-media-pipeline.mjs';
import {approvedContact} from './legal-content.mjs';
const esc=s=>s.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;').replaceAll('>','&gt;');
export function previewExpertise(root,processedRoot,input,out,options={}){
 const items=listMedia(root);
 const assignments=validateMediaAssignments(input,items);
 if(!assignments.length||assignments.some(a=>!a.slot.startsWith('expertise-')))throw Error('Expertise assignments required');
 const prepared=assignments.map(a=>{
  const item=items.find(x=>x.id===a.mediaId),dir=path.join(processedRoot,item.id);
  if(!fs.lstatSync(dir).isDirectory())throw Error('Invalid processed directory');
  const report=JSON.parse(readBounded(path.join(dir,'report.json'),8192).toString('utf8'));
  const bytes=readBounded(path.join(dir,'image.webp'),120*1024);
  const sha=createHash('sha256').update(bytes).digest('hex'),entry=report.files?.find(x=>x.name==='image.webp');
  if(report.media_id!==item.id||report.source_sha256!==item.sha256||report.kind!=='photo'||report.status!=='DRAFT'||report.rights_review!=='PENDING'||report.publication_authorized!==false||!entry||entry.sha256!==sha||entry.bytes!==bytes.length||!Number.isInteger(entry.width)||!Number.isInteger(entry.height)||entry.width<1||entry.width>1200||entry.height<1||entry.height>800||bytes.toString('ascii',0,4)!=='RIFF'||bytes.toString('ascii',8,12)!=='WEBP')throw Error('Invalid expertise processing report');
  return {a,item,bytes,sha,entry,asset:'preview-expertise-'+sha+'.webp'};
 });
 const count=build(out,approvedContact,options);
 const marker='<div class="expertise-grid corporate-expertise-grid">';
 const written=new Set();
 for(const {a,item,bytes,entry,asset} of prepared){
  if(!written.has(asset)){fs.writeFileSync(path.join(out,asset),bytes,{flag:'wx'});written.add(asset);}
  for(const name of a.pages){
   const file=path.join(out,name),html=fs.readFileSync(file,'utf8');
   if(html.split(marker).length!==2)throw Error('Missing or ambiguous expertise grid: '+name);
   const img='<figure class="preview-expertise-image"><img src="'+asset+'" alt="'+esc(name.startsWith('expertise-en-')?item.altEn:item.altFr)+'" width="'+entry.width+'" height="'+entry.height+'" loading="lazy" decoding="async"></figure>';
   fs.writeFileSync(file,html.replace(marker,()=>img+marker).replace('</head>','<link rel="stylesheet" href="/preview-expertise.css"></head>'));
  }
 }
 fs.writeFileSync(path.join(out,'preview-expertise.css'),'.preview-expertise-image{margin:0 0 20px}.preview-expertise-image img{display:block;width:100%;height:auto;max-height:400px;object-fit:cover;border-radius:10px}',{flag:'wx'});
 for(const name of fs.readdirSync(out).filter(n=>n.endsWith('.html'))){
  const file=path.join(out,name);
  fs.writeFileSync(file,fs.readFileSync(file,'utf8').replace(/<meta name="robots"[^>]*>/g,'').replace('</head>','<meta name="robots" content="noindex,nofollow"></head>'));
 }
 fs.writeFileSync(path.join(out,'robots.txt'),'User-agent: *\nDisallow: /\n');
 const result={status:'DRAFT',publication_authorized:false,rights_review:'PENDING',human_review:'PENDING',generated_indexable_routes:count,assignments:prepared.map(({a,asset,sha})=>({...a,asset,sha256:sha}))};
 fs.writeFileSync(path.join(out,'preview-expertise-report.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 return result;
}
