import fs from 'node:fs';
import path from 'node:path';
import {randomUUID} from 'node:crypto';
import {submitReview,decideReview,verifyReviewRecord} from './public-cms-review.mjs';
import {readDesign} from './public-design-store.mjs';
const checkId=id=>{if(typeof id!=='string'||!/^[a-f0-9]{64}$/.test(id))throw Error('Invalid draft identifier');};
function checkRoot(root){const st=fs.lstatSync(root);if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected private review directory');}
function read(root,id,kind){
 checkId(id);checkRoot(root);const name=path.join(root,id+'.'+kind+'.json');
 const fd=fs.openSync(name,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW);
 try{const st=fs.fstatSync(fd);if(!st.isFile()||(st.mode&0o077)!==0||st.size>4096)throw Error('Invalid review file');
 const buffer=Buffer.alloc(4097);let n=0,count;while(n<buffer.length&&(count=fs.readSync(fd,buffer,n,buffer.length-n,null))>0)n+=count;if(n>4096)throw Error('Review too large');
 const record=verifyReviewRecord(JSON.parse(buffer.subarray(0,n).toString('utf8')));
 if(record.draft_id!==id||(kind==='submission')!==(record.status==='SUBMITTED'))throw Error('Review mismatch');return record;
 }finally{fs.closeSync(fd);}
}
function put(root,id,kind,record){
 checkId(id);checkRoot(root);const temp=path.join(root,'.'+randomUUID()+'.tmp');
 const fd=fs.openSync(temp,'wx',0o600);
 try{try{fs.writeFileSync(fd,JSON.stringify(record)+'\n');fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
 fs.linkSync(temp,path.join(root,id+'.'+kind+'.json'));
 }finally{fs.unlinkSync(temp);}
 const dir=fs.openSync(root,'r');try{fs.fsyncSync(dir);}finally{fs.closeSync(dir);}
 return record;
}
// Callers must provide server-authenticated actors and a trusted private root.
// One submission and one final decision per immutable draft. No publication authority.
// Callers must have verified the draft with its own store first.
export function storeVerifiedSubmission(root,draftId,actor){return put(root,draftId,'submission',submitReview(draftId,actor));}
export function storeVerifiedDecision(root,draftId,actor,decision){return put(root,draftId,'decision',decideReview(read(root,draftId,'submission'),actor,decision));}
export function storeReviewSubmission(root,designRoot,draftId,items,actor){
 const draft=readDesign(designRoot,draftId,items);
 const record=submitReview(draft.id,actor);return put(root,draftId,'submission',record);
}
export function storeReviewDecision(root,designRoot,draftId,items,actor,decision){
 readDesign(designRoot,draftId,items);
 const pending=read(root,draftId,'submission'),record=decideReview(pending,actor,decision);
 return put(root,draftId,'decision',record);
}
export function readStoredReview(root,draftId){
 const pending=read(root,draftId,'submission');let decision;
 try{decision=read(root,draftId,'decision');}catch(e){if(e.code==='ENOENT')return pending;throw e;}
 if(decision.submitted_by!==pending.submitted_by)throw Error('Review author mismatch');return decision;
}
