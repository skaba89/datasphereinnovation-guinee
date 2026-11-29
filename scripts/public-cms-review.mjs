import {requireCmsPermission} from './public-cms-permissions.mjs';
// Pure state transition; callers must supply authenticated identities and persist atomically.
// Never grants publication authority.
const id=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,128}$/.test(v);
const hash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
export function submitReview(draftId,actor){
 requireCmsPermission(actor?.role,'draft:submit');
 if(!id(actor.id)||!hash(draftId))throw Error('Invalid review identity');
 return Object.freeze({draft_id:draftId,submitted_by:actor.id,status:'SUBMITTED',publication_authorized:false});
}
export function decideReview(record,actor,decision){
 requireCmsPermission(actor?.role,'draft:review');
 if(!id(actor.id)||!hash(record?.draft_id)||!id(record.submitted_by)||record.status!=='SUBMITTED'||record.publication_authorized!==false||actor.id===record.submitted_by||!['APPROVED','CHANGES_REQUESTED'].includes(decision))throw Error('Invalid review transition');
 return Object.freeze({...record,status:decision,reviewed_by:actor.id,publication_authorized:false});
}
