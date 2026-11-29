import {requireOfficialPhotoDraft} from './public-cms-official-photo.mjs';
import {requireCmsPermission} from './public-cms-permissions.mjs';
const actorId=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,128}$/.test(v);
export function submitPhotoRightsReview(input,actor){
 requireCmsPermission(actor?.role,'draft:submit');if(!actorId(actor.id))throw Error('Invalid actor');
 const draft=requireOfficialPhotoDraft(input);
 return Object.freeze({draft,submitted_by:actor.id,status:'SUBMITTED',publication_authorized:false});
}
export function decidePhotoRightsReview(record,actor,decision){
 requireCmsPermission(actor?.role,'draft:review');
 if(!record||record.status!=='SUBMITTED'||record.publication_authorized!==false||!actorId(record.submitted_by)||!actorId(actor.id)||actor.id===record.submitted_by||!['APPROVED','CHANGES_REQUESTED'].includes(decision))throw Error('Invalid photo review');
 const d=record.draft;
 const draft=requireOfficialPhotoDraft({media_id:d.media_id,sha256:d.sha256,category:d.category,alt:d.alt,credit:d.credit,rights_reference:d.rights_reference});
 if(JSON.stringify(d)!==JSON.stringify(draft))throw Error('Invalid photo draft');
 return Object.freeze({draft,submitted_by:record.submitted_by,reviewed_by:actor.id,status:decision,publication_authorized:false});
}
