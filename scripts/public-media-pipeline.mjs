// Local operator pipeline: validate and process an image before registering its source.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {validateMediaDraft,verifyMediaBytes} from './public-media-inventory.mjs';
import {saveMedia} from './public-media-store.mjs';
const processor=fileURLToPath(new URL('./public_media_process.py',import.meta.url));
const hash=b=>createHash('sha256').update(b).digest('hex');
function readBounded(file,max){
 const fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
 try{
  const st=fs.fstatSync(fd);if(!st.isFile()||st.size>max)throw Error('Invalid input file');
  const buffer=Buffer.alloc(max+1);let n=0;
  while(n<buffer.length){const count=fs.readSync(fd,buffer,n,buffer.length-n,null);if(!count)break;n+=count;}
  if(n>max)throw Error('Input too large');return buffer.subarray(0,n);
 }finally{fs.closeSync(fd);}
}
export function importProcessedMedia(root,input,source,output,{python='python3'}={}){
 const draft=validateMediaDraft(input),raw=readBounded(source,2*1024*1024);
 verifyMediaBytes(draft,raw);
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-media-import-'));
 try{
  const snapshot=path.join(tmp,'source.bin'),processed=path.join(tmp,'processed');
  fs.writeFileSync(snapshot,raw,{flag:'wx',mode:0o600});
  const child=spawnSync(python,[processor,snapshot,processed,'--kind',draft.kind],{encoding:'utf8',timeout:60000,maxBuffer:65536});
  if(child.error||child.status!==0)throw Error('Image processing failed');
  const report=JSON.parse(readBounded(path.join(processed,'report.json'),8192).toString('utf8'));
  if(report.source_sha256!==draft.sha256||report.kind!==draft.kind||report.publication_authorized!==false||report.status!=='DRAFT'||report.rights_review!=='PENDING'||!Array.isArray(report.files)||report.files.length!==2)throw Error('Invalid processor report');
  const expected=['image.webp','thumbnail.webp'];
  const files=expected.map(name=>{
   const entry=report.files.find(x=>x.name===name);
   const data=readBounded(path.join(processed,name),180*1024);
   if(!entry||entry.sha256!==hash(data)||entry.bytes!==data.length)throw Error('Processed file mismatch');
   return {name,data};
  });
  // Output must be a new private directory. It is separate from the original inventory.
  fs.mkdirSync(output,{mode:0o700});
  try{
   for(const {name,data} of files)fs.writeFileSync(path.join(output,name),data,{flag:'wx',mode:0o600});
   fs.writeFileSync(path.join(output,'report.json'),JSON.stringify({...report,media_id:draft.id},null,2)+'\n',{flag:'wx',mode:0o600});
   const saved=saveMedia(root,input,snapshot);
   return {media:saved,processing:report,publication_authorized:false};
  }catch(error){fs.rmSync(output,{recursive:true,force:true});throw error;}
 }finally{fs.rmSync(tmp,{recursive:true,force:true});}
}
export {readBounded};
