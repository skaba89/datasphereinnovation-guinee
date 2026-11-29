import {designByteLimit} from './public-editorial-contract.mjs';
// Private immutable design records; no application or publication authority.
import fs from 'node:fs';
import path from 'node:path';
import {randomUUID} from 'node:crypto';
import {verifyDesignDraft} from './public-design-draft.mjs';
import {readBounded} from './public-media-pipeline.mjs';
const idPattern=/^[a-f0-9]{64}$/;
const limit=designByteLimit;
function checkRoot(root){
 const st=fs.lstatSync(root);
 if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected a private design directory');
}
export function readDesign(root,id,items){
 if(typeof id!=='string'||!idPattern.test(id))throw Error('Invalid design identifier');
 checkRoot(root);
 const record=verifyDesignDraft(JSON.parse(readBounded(path.join(root,id+'.json'),limit).toString('utf8')),items);
 if(record.id!==id)throw Error('Design filename mismatch');
 return record;
}
export function saveDesign(root,record,items){
 const verified=verifyDesignDraft(record,items);
 const data=JSON.stringify(verified,null,2)+'\n';
 if(Buffer.byteLength(data)>limit)throw Error('Design record too large');
 fs.mkdirSync(root,{recursive:true,mode:0o700});
 checkRoot(root);
 const target=path.join(root,verified.id+'.json'),temp=path.join(root,'.'+randomUUID()+'.tmp');
 let created=false;
 try{
  const fd=fs.openSync(temp,'wx',0o600);
  created=true;
  try{fs.writeFileSync(fd,data);fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
  try{fs.linkSync(temp,target);}
  catch(error){
   if(error.code!=='EEXIST')throw error;
   readDesign(root,verified.id,items);
  }
  return verified;
 }finally{if(created)fs.unlinkSync(temp);}
}
