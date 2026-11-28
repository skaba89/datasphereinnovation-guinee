import fs from 'node:fs';
import {listMedia,saveMedia} from './public-media-store.mjs';
const [action,root,meta,source,...extra]=process.argv.slice(2);
if(!root||extra.length)throw Error('Usage: media-library.mjs list PRIVATE_DIR | add PRIVATE_DIR METADATA.json IMAGE');
if(action==='list'&&!meta&&!source)console.log(JSON.stringify(listMedia(root),null,2));
else if(action==='add'&&meta&&source){
 const fd=fs.openSync(meta,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
 try{const st=fs.fstatSync(fd);if(!st.isFile()||st.size>8192)throw Error('Invalid metadata file');
 const buffer=Buffer.alloc(8193);let n=0;while(n<buffer.length){const c=fs.readSync(fd,buffer,n,buffer.length-n,null);if(!c)break;n+=c;}if(n>8192)throw Error('Metadata too large');
 console.log(JSON.stringify(saveMedia(root,JSON.parse(buffer.subarray(0,n).toString('utf8')),source),null,2));
 }finally{fs.closeSync(fd);}
}else throw Error('Invalid command');
