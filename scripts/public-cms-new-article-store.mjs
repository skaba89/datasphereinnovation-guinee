import fs from 'node:fs';
import path from 'node:path';
import {createHash,randomUUID} from 'node:crypto';
import {requireNewArticleDraft} from './public-cms-new-article.mjs';
const limit=128*1024;
const hash=v=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
function check(root){const st=fs.lstatSync(root);if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected private article directory');}
export function readNewArticle(root,id){
 if(typeof id!=='string'||!/^[a-f0-9]{64}$/.test(id))throw Error('Invalid article identifier');
 check(root);const fd=fs.openSync(path.join(root,id+'.json'),fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
 try{
 const st=fs.fstatSync(fd);if(!st.isFile()||(st.mode&0o077)!==0||st.size>limit)throw Error('Invalid article file');
 const buf=Buffer.alloc(limit+1);let n=0,k;while(n<buf.length&&(k=fs.readSync(fd,buf,n,buf.length-n,null))>0)n+=k;if(n>limit)throw Error('Article too large');
 const record=JSON.parse(buf.subarray(0,n).toString('utf8')),draft=requireNewArticleDraft({slug:record.slug,fr:record.fr,en:record.en});
 if(JSON.stringify(record)!==JSON.stringify(draft)||hash(draft)!==id)throw Error('Article integrity failure');
 return {id,...draft};
 }finally{fs.closeSync(fd);}
}
export function saveNewArticle(root,input){
 check(root);const draft=requireNewArticleDraft(input),id=hash(draft),data=JSON.stringify(draft);
 if(Buffer.byteLength(data)>limit)throw Error('Article too large');
 const temp=path.join(root,'.'+randomUUID()+'.tmp'),target=path.join(root,id+'.json'),fd=fs.openSync(temp,'wx',0o600);
 try{try{fs.writeFileSync(fd,data);fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
 try{fs.linkSync(temp,target);}catch(e){if(e.code!=='EEXIST')throw e;readNewArticle(root,id);}
 }finally{fs.unlinkSync(temp);}
 const dir=fs.openSync(root,'r');try{fs.fsyncSync(dir);}finally{fs.closeSync(dir);}
 return {id,...draft};
}
