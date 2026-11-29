import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {appendAuditStore,readAuditStore} from './public-cms-audit-store.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-audit-store-'));
try{
 const initial={schema_version:1,event_count:0,head:null};
 const input={actorId:'operator',action:'draft.created',draftId:'a'.repeat(64),occurredAt:'2026-01-01T00:00:00.000Z'};
 const a=appendAuditStore(root,initial,input);
 const b=appendAuditStore(root,a.checkpoint,{...input,action:'draft.updated'});
 assert.equal(b.publication_authorized,false);
 assert.deepEqual(readAuditStore(root,b.checkpoint),[a.event,b.event]);
 const names=fs.readdirSync(root).sort();assert.equal(names.length,2);
 assert.equal(fs.statSync(path.join(root,names[0])).mode&0o077,0);
 fs.unlinkSync(path.join(root,names[1]));
 assert.throws(()=>readAuditStore(root,b.checkpoint));
 assert.deepEqual(readAuditStore(root,a.checkpoint),[a.event]);
 fs.writeFileSync(path.join(root,names[0]),JSON.stringify([{...a.event,actor_id:'altered'}]));
 assert.throws(()=>readAuditStore(root,a.checkpoint));
}finally{fs.rmSync(root,{recursive:true,force:true});}
console.log('Audit private store PASS');
