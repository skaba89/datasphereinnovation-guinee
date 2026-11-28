// Immutable local design manifest: no publication authority.
import {createHash} from 'node:crypto';
import {verifyThemeDraft} from './public-theme-drafts.mjs';
import {validateMediaAssignments} from './public-media-slots.mjs';
export function createDesignDraft(theme,assignments,items){
 const verifiedTheme=theme===null?null:verifyThemeDraft(theme);
 const media=validateMediaAssignments(assignments,items).map(a=>Object.freeze({slot:a.slot,mediaId:a.mediaId,source_sha256:a.source_sha256})).sort((a,b)=>a.slot<b.slot?-1:a.slot>b.slot?1:0);
 const payload={schema_version:1,theme:verifiedTheme,media:Object.freeze(media)};
 const id=createHash('sha256').update(JSON.stringify(payload)).digest('hex');
 return Object.freeze({...payload,id,status:'DRAFT',publication_authorized:false});
}
export function verifyDesignDraft(record,items){
 const keys=['schema_version','theme','media','id','status','publication_authorized'];
 if(!record||typeof record!=='object'||Array.isArray(record)||Object.keys(record).length!==keys.length||!keys.every(k=>Object.hasOwn(record,k))||record.schema_version!==1||record.status!=='DRAFT'||record.publication_authorized!==false||!Array.isArray(record.media))throw Error('Invalid design draft');
 const expected=createDesignDraft(record.theme,record.media.map(m=>{
  if(!m||typeof m!=='object'||Object.keys(m).length!==3||!Object.hasOwn(m,'slot')||!Object.hasOwn(m,'mediaId')||!Object.hasOwn(m,'source_sha256'))throw Error('Invalid design media record');
  return {slot:m.slot,mediaId:m.mediaId};
 }),items);
 if(record.id!==expected.id||JSON.stringify(record.media)!==JSON.stringify(expected.media))throw Error('Design draft integrity mismatch');
 return expected;
}
