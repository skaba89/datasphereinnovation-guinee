import {verifyCmsAuditChain} from './public-cms-audit-event.mjs';
const hash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
// Checkpoints must be retained in a separately trusted store; not an external anchor by themselves.
export function verifyAuditCheckpoint(events,checkpoint){
 if(!checkpoint||typeof checkpoint!=='object'||Array.isArray(checkpoint)||Object.keys(checkpoint).length!==3||!['schema_version','event_count','head'].every(k=>Object.hasOwn(checkpoint,k))||checkpoint.schema_version!==1||!Number.isSafeInteger(checkpoint.event_count)||checkpoint.event_count<0||checkpoint.event_count>100000||!Array.isArray(events)||events.length<checkpoint.event_count)return false;
 if(checkpoint.event_count===0?checkpoint.head!==null:!hash(checkpoint.head))return false;
 return verifyCmsAuditChain(events.slice(0,checkpoint.event_count),checkpoint.head)&&verifyCmsAuditChain(events,events.length?events.at(-1)?.event_hash:null);
}
export function createAuditCheckpoint(events,previous){
 if(!verifyAuditCheckpoint(events,previous))throw Error('Audit history does not match trusted checkpoint');
 return Object.freeze({schema_version:1,event_count:events.length,head:events.length?events.at(-1).event_hash:null});
}
