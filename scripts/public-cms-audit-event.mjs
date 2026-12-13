import {createHash} from 'node:crypto';
const actions=new Set(['draft.created','draft.updated','draft.submitted','review.approved','review.changes_requested','restore.planned','release.exported','release.rolled_back','release.withdrawn']);
const id=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,128}$/.test(v);
const hash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
// Metadata only. No draft text, credentials, request bodies or publication authority.
export function createCmsAuditEvent({actorId,action,draftId,occurredAt,previousHash=null}){
 if(!id(actorId)||!actions.has(action)||!hash(draftId)||!(previousHash===null||hash(previousHash)))throw Error('Invalid audit metadata');
 if(typeof occurredAt!=='string'||!Number.isFinite(Date.parse(occurredAt))||new Date(occurredAt).toISOString()!==occurredAt)throw Error('Invalid audit timestamp');
 const payload={schema_version:1,actor_id:actorId,action,draft_id:draftId,occurred_at:occurredAt,previous_hash:previousHash};
 return Object.freeze({...payload,event_hash:createHash('sha256').update(JSON.stringify(payload)).digest('hex')});
}
export function verifyCmsAuditEvent(event,expectedPreviousHash){
 try{
  const expected=createCmsAuditEvent({actorId:event.actor_id,action:event.action,draftId:event.draft_id,occurredAt:event.occurred_at,previousHash:event.previous_hash});
  return event.previous_hash===expectedPreviousHash&&Object.keys(event).length===Object.keys(expected).length&&Object.keys(expected).every(k=>Object.hasOwn(event,k)&&event[k]===expected[k]);
 }catch{return false;}
}

 // Verify an ordered chain against a separately trusted head (including truncation).
 export function verifyCmsAuditChain(events,expectedHead){
  if(!Array.isArray(events)||events.length>100000||!(expectedHead===null||hash(expectedHead)))return false;
  let previous=null;const seen=new Set();
  for(const event of events){
   if(!verifyCmsAuditEvent(event,previous)||seen.has(event.event_hash))return false;
   previous=event.event_hash;seen.add(previous);
  }
  return previous===expectedHead;
 }
