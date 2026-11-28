// Portable preview catalog with bounded, verified thumbnail bytes; never publishes.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {listMedia} from './public-media-store.mjs';
import {readBounded} from './public-media-pipeline.mjs';
export function exportThumbnailCatalog(root,processedRoot){
 const items=listMedia(root).map(item=>{
  const dir=path.join(processedRoot,item.id);
  if(!fs.existsSync(dir))return item;
  if(!fs.lstatSync(dir).isDirectory())throw Error('Invalid processed directory');
  const report=JSON.parse(readBounded(path.join(dir,'report.json'),8192).toString('utf8'));
  if(report.media_id!==item.id||report.source_sha256!==item.sha256||report.kind!==item.kind||report.status!=='DRAFT'||report.rights_review!=='PENDING'||report.publication_authorized!==false)throw Error('Invalid thumbnail report');
  const entry=report.files.find(x=>x.name==='thumbnail.webp');
  const bytes=readBounded(path.join(dir,'thumbnail.webp'),20*1024);
  if(!entry||entry.bytes!==bytes.length||entry.sha256!==createHash('sha256').update(bytes).digest('hex')||bytes.toString('ascii',0,4)!=='RIFF'||bytes.toString('ascii',8,12)!=='WEBP'||!Number.isInteger(entry.width)||!Number.isInteger(entry.height)||entry.width<1||entry.width>320||entry.height<1||entry.height>240)throw Error('Invalid thumbnail');
  return {...item,thumbnail:{base64:bytes.toString('base64'),sha256:entry.sha256,width:entry.width,height:entry.height}};
 });
 const catalog={schema_version:1,publication_authorized:false,items};
 if(items.length>2000||Buffer.byteLength(JSON.stringify(catalog))>4*1024*1024)throw Error('Catalog exceeds browser limits');
 return catalog;
}
