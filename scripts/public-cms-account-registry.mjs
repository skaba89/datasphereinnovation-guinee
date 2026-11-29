import fs from 'node:fs';
import {cmsPermissions} from './public-cms-permissions.mjs';
const max=1024*1024;
const id=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,128}$/.test(v);
export function createCmsAccountRegistry(records){
 if(!Array.isArray(records)||records.length>1000)throw Error('Invalid account registry');
 const accounts=new Map();
 for(const r of records){
  if(!r||typeof r!=='object'||Array.isArray(r)||Object.keys(r).length!==4||!['id','role','active','password_hash'].every(k=>Object.hasOwn(r,k))||!id(r.id)||!cmsPermissions(r.role).length||typeof r.active!=='boolean'||typeof r.password_hash!=='string'||!/^scrypt-v1\$[a-f0-9]{64}\$[a-f0-9]{64}$/.test(r.password_hash)||accounts.has(r.id))throw Error('Invalid account record');
  accounts.set(r.id,Object.freeze({id:r.id,role:r.role,active:r.active,password_hash:r.password_hash}));
 }
 return Object.freeze({lookup(id){return accounts.get(id)??null;},count(){return accounts.size;}});
}
export function readCmsAccountRegistry(file){
 const fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
 try{
 const st=fs.fstatSync(fd);if(!st.isFile()||(st.mode&0o077)!==0||st.size>max)throw Error('Expected private account file');
 const buf=Buffer.alloc(max+1);let n=0,k;while(n<buf.length&&(k=fs.readSync(fd,buf,n,buf.length-n,null))>0)n+=k;
 if(n>max)throw Error('Account registry too large');
 return createCmsAccountRegistry(JSON.parse(buf.subarray(0,n).toString('utf8')));
 }finally{fs.closeSync(fd);}
}
