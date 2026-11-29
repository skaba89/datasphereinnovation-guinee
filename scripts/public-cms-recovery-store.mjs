import fs from 'node:fs';
import path from 'node:path';
import {randomUUID} from 'node:crypto';
const validId=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,128}$/.test(v);
function check(root){const st=fs.lstatSync(root);if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected private recovery directory');}
function validate(h){if(!Array.isArray(h)||h.length>16||h.some(v=>typeof v!=='string'||!/^[a-f0-9]{64}$/.test(v))||new Set(h).size!==h.length)throw Error('Invalid recovery hashes');return h;}
function read(file){
 const fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
 try{const st=fs.fstatSync(fd);if(!st.isFile()||(st.mode&0o077)!==0||st.size>2048)throw Error('Invalid recovery file');
 const buf=Buffer.alloc(2049);let n=0,k;while(n<buf.length&&(k=fs.readSync(fd,buf,n,buf.length-n,null))>0)n+=k;
 if(n>2048)throw Error('Recovery file too large');return validate(JSON.parse(buf.subarray(0,n).toString('utf8')));
 }finally{fs.closeSync(fd);}
}
export function createCmsRecoveryStore(root,recovery){
 check(root);
 function write(target,hashes,initial){
 const temp=path.join(root,'.'+randomUUID()+'.tmp'),fd=fs.openSync(temp,'wx',0o600);
 try{try{fs.writeFileSync(fd,JSON.stringify(validate(hashes))+'\n');fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
 if(initial)fs.linkSync(temp,target);else fs.renameSync(temp,target);
 }finally{if(fs.existsSync(temp))fs.unlinkSync(temp);}
 const dir=fs.openSync(root,'r');try{fs.fsyncSync(dir);}finally{fs.closeSync(dir);}
 }
 return Object.freeze({
 initialize(actor,count=8){if(!validId(actor))throw Error('Invalid actor');check(root);const bundle=recovery.generate(actor,count);write(path.join(root,actor+'.json'),bundle.hashes,true);return bundle.codes;},
 consume(actor,code){if(!validId(actor))return false;check(root);const lock=path.join(root,actor+'.lock'),target=path.join(root,actor+'.json');
 let fd;try{fd=fs.openSync(lock,'wx',0o600);}catch(e){if(e.code==='EEXIST')return false;throw e;}
 try{let hashes;try{hashes=read(target);}catch(e){if(e.code==='ENOENT')return false;throw e;}
 const remaining=recovery.consume(actor,code,hashes);if(remaining===null)return false;write(target,remaining,false);return true;
 }finally{fs.closeSync(fd);fs.unlinkSync(lock);}
 }
 });
}
