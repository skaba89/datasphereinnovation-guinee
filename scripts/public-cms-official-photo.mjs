const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
function text(v,max){if(typeof v!=='string'||!v.trim()||v!==v.trim()||Array.from(v).length>max||/[<>\u0000-\u001f\u007f]/.test(v))throw Error('Invalid photo metadata');return v;}
export function requireOfficialPhotoDraft(input){
 if(!exact(input,['media_id','sha256','category','alt','credit','rights_reference'])||typeof input.media_id!=='string'||!/^[a-zA-Z0-9_-]{1,128}$/.test(input.media_id)||typeof input.sha256!=='string'||!/^[a-f0-9]{64}$/.test(input.sha256)||!['leadership','team','office','event','project'].includes(input.category)||!exact(input.alt,['fr','en']))throw Error('Invalid photo draft');
 return {schema_version:1,media_id:input.media_id,sha256:input.sha256,category:input.category,alt:{fr:text(input.alt.fr,200),en:text(input.alt.en,200)},credit:text(input.credit,200),rights_reference:text(input.rights_reference,200),rights_status:'PENDING_REVIEW',publication_authorized:false};
}
