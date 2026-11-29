import {verifyReviewRecord} from './public-cms-review.mjs';
import {verifyCmsAuditChain} from './public-cms-audit-event.mjs';
export function expectedReviewAudit(record){
 const r=verifyReviewRecord(record);
 const entries=[{actor_id:r.submitted_by,action:'draft.submitted',draft_id:r.draft_id}];
 if(r.status!=='SUBMITTED')entries.push({actor_id:r.reviewed_by,action:r.status==='APPROVED'?'review.approved':'review.changes_requested',draft_id:r.draft_id});
 return entries;
}
export function reconcileReviewAudit(record,events,head){
 if(!verifyCmsAuditChain(events,head))throw Error('Invalid audit chain');
 const expected=expectedReviewAudit(record);
 let cursor=-1;
 const missing=[];
 for(const item of expected){const index=events.findIndex((event,i)=>i>cursor&&Object.entries(item).every(([k,v])=>event[k]===v));if(index<0)missing.push(item);else cursor=index;}
 return {complete:missing.length===0,missing,publication_authorized:false};
}
