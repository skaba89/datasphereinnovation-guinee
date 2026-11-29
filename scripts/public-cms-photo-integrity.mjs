import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {requireOfficialPhotoDraft} from './public-cms-official-photo.mjs';
const limit=10*1024*1024;
export function verifyOfficialPhotoFile(root,input){
 const draft=requireOfficialPhotoDraft(input),st=fs.lstatSync(root);
 if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected private media directory');
 const fd=fs.openSync(path.join(root,draft.media_id),fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
 try{
 const stat=fs.fstatSync(fd);if(!stat.isFile()||(stat.mode&0o077)!==0||stat.size<12||stat.size>limit)throw Error('Invalid media file');
 const buf=Buffer.alloc(limit+1);let n=0,k;while(n<buf.length&&(k=fs.readSync(fd,buf,n,buf.length-n,null))>0)n+=k;
 if(n!==stat.size||n>limit)throw Error('Media size changed');
 const bytes=buf.subarray(0,n),sha=createHash('sha256').update(bytes).digest('hex');
 if(sha!==draft.sha256)throw Error('Media integrity failure');
 const format=bytes.subarray(0,8).equals(Buffer.from('89504e470d0a1a0a','hex'))?'png':bytes[0]===255&&bytes[1]===216&&bytes[2]===255?'jpeg':bytes.toString('ascii',0,4)==='RIFF'&&bytes.toString('ascii',8,12)==='WEBP'?'webp':null;
 if(!format)throw Error('Unsupported media signature');
 return {...draft,byte_length:n,format,integrity_verified:true,decode_verified:false,publication_authorized:false};
 }finally{fs.closeSync(fd);}
}
