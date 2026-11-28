// Local operator inventory; use a private directory outside any served tree.
import fs from 'node:fs';
import path from 'node:path';
import {validateMediaDraft,verifyMediaBytes} from './public-media-inventory.mjs';
const keys=['id','kind','sourceUrl','rights','altFr','altEn','sha256'];
function readBounded(file,max){
 const fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
 try{const st=fs.fstatSync(fd);if(!st.isFile()||st.size>max)throw Error('Invalid draft file');
 const bytes=Buffer.alloc(max+1);let n=0;while(n<bytes.length){const count=fs.readSync(fd,bytes,n,bytes.length-n,null);if(!count)break;n+=count;}
 if(n>max)throw Error('File too large');return bytes.subarray(0,n);
 }finally{fs.closeSync(fd);}
}
export function listMedia(root){
 return fs.readdirSync(root).filter(n=>/^[a-z0-9][a-z0-9-]{0,63}$/.test(n)).sort().map(id=>{
  const dir=path.join(root,id);if(!fs.lstatSync(dir).isDirectory())throw Error('Invalid resource directory');
  const record=JSON.parse(readBounded(path.join(dir,'metadata.json'),8192).toString('utf8'));
  const draft=validateMediaDraft(Object.fromEntries(keys.map(k=>[k,record[k]])));
  if(draft.id!==id||JSON.stringify(record)!==JSON.stringify(draft))throw Error('Invalid resource record');
  verifyMediaBytes(draft,readBounded(path.join(dir,'source.bin'),2*1024*1024));
  return draft;
 });
}
export function saveMedia(root,input,source){
 const draft=validateMediaDraft(input),bytes=readBounded(source,2*1024*1024);
 verifyMediaBytes(draft,bytes);
 fs.mkdirSync(root,{recursive:true,mode:0o700});
 if(!fs.lstatSync(root).isDirectory())throw Error('Invalid inventory root');
 // Serialize cooperating local writers; an abandoned lock requires operator review.
 const lock=path.join(root,'.write-lock');fs.mkdirSync(lock,{mode:0o700});
 try{
  const existing=listMedia(root);
  if(existing.some(x=>x.id===draft.id))throw Error('Resource identifier already exists');
  if(existing.some(x=>x.sha256===draft.sha256))throw Error('Duplicate source image');
  const temp=fs.mkdtempSync(path.join(root,'.draft-'));
  try{
   fs.writeFileSync(path.join(temp,'source.bin'),bytes,{flag:'wx',mode:0o600});
   fs.writeFileSync(path.join(temp,'metadata.json'),JSON.stringify(draft,null,2)+'\n',{flag:'wx',mode:0o600});
   fs.renameSync(temp,path.join(root,draft.id));
  }finally{fs.rmSync(temp,{recursive:true,force:true});}
  return draft;
 }finally{fs.rmdirSync(lock);}
}
