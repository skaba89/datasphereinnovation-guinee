// Local-only solution preview, separate from the production generator.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {build} from './build-public-site.mjs';
import {publicSolutionFamilies} from './public-solution-families.mjs';
import {listMedia} from './public-media-store.mjs';
import {validateMediaAssignments} from './public-media-slots.mjs';
import {readBounded} from './public-media-pipeline.mjs';
import {approvedContact} from './legal-content.mjs';
const esc=s=>s.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;').replaceAll('>','&gt;');
export function previewSolutions(root,processedRoot,input,out,options={}){
 const items=listMedia(root);
 const assignments=validateMediaAssignments(input,items);
 if(!assignments.length||assignments.some(a=>!a.slot.startsWith('solution-')))throw Error('Solution assignments required');
 const prepared=assignments.map(a=>{
  const item=items.find(x=>x.id===a.mediaId),dir=path.join(processedRoot,item.id);
  if(!fs.lstatSync(dir).isDirectory())throw Error('Invalid processed directory');
  const report=JSON.parse(readBounded(path.join(dir,'report.json'),8192).toString('utf8'));
  const bytes=readBounded(path.join(dir,'image.webp'),80*1024);
  const sha=createHash('sha256').update(bytes).digest('hex'),entry=report.files?.find(x=>x.name==='image.webp');
  if(report.media_id!==item.id||report.source_sha256!==item.sha256||report.kind!=='illustration'||report.status!=='DRAFT'||report.rights_review!=='PENDING'||report.publication_authorized!==false||!entry||entry.sha256!==sha||entry.bytes!==bytes.length||!Number.isInteger(entry.width)||!Number.isInteger(entry.height)||entry.width<1||entry.width>800||entry.height<1||entry.height>600||bytes.toString('ascii',0,4)!=='RIFF'||bytes.toString('ascii',8,12)!=='WEBP')throw Error('Invalid solution processing report');
  return {a,item,bytes,sha,entry,asset:'preview-solution-'+sha+'.webp'};
 });
 const count=build(out,approvedContact,options);
 const updated=new Map();
 const written=new Set();
 for(const {a,item,bytes,entry,asset} of prepared){
  if(!written.has(asset)){fs.writeFileSync(path.join(out,asset),bytes,{flag:'wx'});written.add(asset);}
  for(const name of a.pages){
   const file=path.join(out,name),html=updated.get(name)??fs.readFileSync(file,'utf8');
   const en=name==='offers-saas.html',family=publicSolutionFamilies.find(f=>'solution-'+f.sector===a.slot);
   const marker='<article><h3>'+esc(family[en?'en':'fr'].title)+'</h3>';
   if(html.split(marker).length!==2)throw Error('Missing or ambiguous solution card: '+name+' '+a.slot);
   const img='<figure class="preview-solution-image"><img src="'+asset+'" alt="'+esc(en?item.altEn:item.altFr)+'" width="'+entry.width+'" height="'+entry.height+'" loading="lazy" decoding="async"></figure>';
   updated.set(name,html.replace(marker,()=>'<article>'+img+marker.slice('<article>'.length)));

  }
 }
 for(const [name,html] of updated)fs.writeFileSync(path.join(out,name),html.replace('</head>','<link rel="stylesheet" href="/preview-solution.css"></head>'));
 fs.writeFileSync(path.join(out,'preview-solution.css'),'.preview-solution-image{margin:0 0 20px}.preview-solution-image img{display:block;width:100%;height:auto;max-height:200px;object-fit:cover;border-radius:10px}',{flag:'wx'});
 for(const name of fs.readdirSync(out).filter(n=>n.endsWith('.html'))){
  const file=path.join(out,name);
  fs.writeFileSync(file,fs.readFileSync(file,'utf8').replace(/<meta name="robots"[^>]*>/g,'').replace('</head>','<meta name="robots" content="noindex,nofollow"></head>'));
 }
 fs.writeFileSync(path.join(out,'robots.txt'),'User-agent: *\nDisallow: /\n');
 const result={status:'DRAFT',publication_authorized:false,rights_review:'PENDING',human_review:'PENDING',generated_indexable_routes:count,assignments:prepared.map(({a,asset,sha})=>({...a,asset,sha256:sha}))};
 fs.writeFileSync(path.join(out,'preview-solution-report.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 return result;
}
