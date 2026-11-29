import fs from 'node:fs';
import path from 'node:path';
import {randomUUID} from 'node:crypto';
const id=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,128}$/.test(v);
function check(root){const st=fs.lstatSync(root);if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected private MFA directory');}
export function createMfaRegistry(root,vault){
 check(root);
 return Object.freeze({
 enroll(actor,secret){
 if(!id(actor))throw Error('Invalid actor');check(root);
 const record=vault.seal(actor,secret),temp=path.join(root,'.'+randomUUID()+'.tmp'),target=path.join(root,actor+'.json');
 const fd=fs.openSync(temp,'wx',0o600);
 try{try{fs.writeFileSync(fd,JSON.stringify(record)+'\n');fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
 fs.linkSync(temp,target);
 }finally{fs.unlinkSync(temp);}
 const dir=fs.openSync(root,'r');try{fs.fsyncSync(dir);}finally{fs.closeSync(dir);}
 },
 lookup(actor){
 if(!id(actor))throw Error('Invalid actor');check(root);
 let fd;try{fd=fs.openSync(path.join(root,actor+'.json'),fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);}catch(e){if(e.code==='ENOENT')return null;throw e;}
 try{const st=fs.fstatSync(fd);if(!st.isFile()||(st.mode&0o077)!==0||st.size>4096)throw Error('Invalid MFA record');
 const buf=Buffer.alloc(4097);let n=0,k;while(n<buf.length&&(k=fs.readSync(fd,buf,n,buf.length-n,null))>0)n+=k;if(n>4096)throw Error('MFA record too large');
 return vault.open(actor,JSON.parse(buf.subarray(0,n).toString('utf8')));
 }finally{fs.closeSync(fd);}
 }
 });
}
