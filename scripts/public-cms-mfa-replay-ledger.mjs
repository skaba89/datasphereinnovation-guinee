import fs from 'node:fs';
import path from 'node:path';
import {randomUUID} from 'node:crypto';
const validId=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,128}$/.test(v);
function check(root){const st=fs.lstatSync(root);if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected private replay directory');}
function read(file){
 let fd;try{fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);}catch(e){if(e.code==='ENOENT')return -1;throw e;}
 try{const st=fs.fstatSync(fd);if(!st.isFile()||(st.mode&0o077)!==0||st.size>32)throw Error('Invalid replay record');
 const buf=Buffer.alloc(33);const n=fs.readSync(fd,buf,0,buf.length,null);const raw=buf.subarray(0,n).toString('utf8');
 if(!/^(0|[1-9][0-9]{0,15})\n$/.test(raw)||!Number.isSafeInteger(Number(raw)))throw Error('Invalid replay record');return Number(raw);
 }finally{fs.closeSync(fd);}
}
export function reserveMfaCounter(root,actor,counter){
 if(!validId(actor)||!Number.isSafeInteger(counter)||counter<0)throw Error('Invalid replay counter');
 check(root);
 const lock=path.join(root,actor+'.lock'),target=path.join(root,actor+'.counter');
 let fd;try{fd=fs.openSync(lock,'wx',0o600);}catch(e){if(e.code==='EEXIST')return false;throw e;}
 const temp=path.join(root,'.'+randomUUID()+'.tmp');let created=false;
 try{
 if(counter<=read(target))return false;
 const out=fs.openSync(temp,'wx',0o600);created=true;
 try{fs.writeFileSync(out,String(counter)+'\n');fs.fsyncSync(out);}finally{fs.closeSync(out);}
 fs.renameSync(temp,target);created=false;
 const dir=fs.openSync(root,'r');try{fs.fsyncSync(dir);}finally{fs.closeSync(dir);}
 return true;
 }finally{if(created)fs.unlinkSync(temp);fs.closeSync(fd);fs.unlinkSync(lock);}
}
