import fs from 'node:fs';
import path from 'node:path';
import {randomUUID} from 'node:crypto';
import {createCmsAuditEvent} from './public-cms-audit-event.mjs';
import {verifyAuditCheckpoint,createAuditCheckpoint} from './public-cms-audit-checkpoint.mjs';
const limit=16*1024*1024;
function checkRoot(root){const st=fs.lstatSync(root);if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected private audit directory');}
function readFile(root,name){
 const fd=fs.openSync(path.join(root,name),fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
 try{const st=fs.fstatSync(fd);if(!st.isFile()||(st.mode&0o077)!==0||st.size>limit)throw Error('Invalid audit snapshot');
 const chunks=[];let size=0;const buf=Buffer.alloc(65536);let n;
 while((n=fs.readSync(fd,buf,0,buf.length,null))>0){size+=n;if(size>limit)throw Error('Audit snapshot too large');chunks.push(Buffer.from(buf.subarray(0,n)));}
 return JSON.parse(Buffer.concat(chunks).toString('utf8'));
 }finally{fs.closeSync(fd);}
}
// Private single-host snapshot store. An external trusted checkpoint is mandatory.
// Callers authenticate actors; this module does not grant publication authority.
export function readAuditStore(root,checkpoint){
 checkRoot(root);
 const names=fs.readdirSync(root).filter(n=>/^audit-[0-9]{6}\.json$/.test(n)).sort();
 if(names.length>100000)throw Error('Audit store limit');
 for(let i=0;i<names.length;i++)if(names[i]!=='audit-'+String(i+1).padStart(6,'0')+'.json')throw Error('Audit snapshot gap');
 const events=names.length?readFile(root,names.at(-1)):[];
 if(!Array.isArray(events)||events.length!==names.length||!verifyAuditCheckpoint(events,checkpoint))throw Error('Audit history mismatch');
 return events;
}
export function appendAuditStore(root,checkpoint,input){
 const events=readAuditStore(root,checkpoint);
 if(events.length>=100000)throw Error('Audit store limit');
 const event=createCmsAuditEvent({...input,previousHash:events.at(-1)?.event_hash??null});
 const next=[...events,event],nextCheckpoint=createAuditCheckpoint(next,checkpoint);
 const data=JSON.stringify(next)+'\n';if(Buffer.byteLength(data)>limit)throw Error('Audit snapshot too large');
 const temp=path.join(root,'.'+randomUUID()+'.tmp'),target=path.join(root,'audit-'+String(next.length).padStart(6,'0')+'.json');
 const fd=fs.openSync(temp,'wx',0o600);
 try{try{fs.writeFileSync(fd,data);fs.fsyncSync(fd);}finally{fs.closeSync(fd);}fs.linkSync(temp,target);}
 finally{fs.unlinkSync(temp);}
 const dir=fs.openSync(root,'r');try{fs.fsyncSync(dir);}finally{fs.closeSync(dir);}
 return {event,checkpoint:nextCheckpoint,publication_authorized:false};
}
