// Human sign-off record: checks structure and release binding, not truth of evidence.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {legalReadiness,approvedContact} from './legal-content.mjs';
export const required=['ci_exact_sha','commercial_contact','legal_privacy_review','dns_proxy_review','rec_isolation','rollback_plan','owner_approval'];
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const own=(v,k)=>object(v)&&Object.hasOwn(v,k);
const value=s=>typeof s==='string'&&s.trim().length>=3&&!/^(todo|tbd|pending|example|placeholder|a confirmer|à confirmer|non validé)$/i.test(s.trim());
// Publication stays blocked until every legal field is officially confirmed (V161).
export function validate(record,sha,legal=legalReadiness()){
 const checks={};
 checks.legal_identity=legal?.complete===true&&Array.isArray(legal.missing)&&legal.missing.length===0;
 checks.revision=typeof sha==='string'&&/^[a-f0-9]{40}$/.test(sha)&&own(record,'sha')&&record.sha===sha;
 checks.domain=own(record,'domain')&&record.domain==='dsig-consulting.com';
 checks.contact=own(record,'email')&&record.email===approvedContact;
 for(const key of required){const item=own(record,'gates')&&own(record.gates,key)?record.gates[key]:null;checks[key]=own(item,'status')&&item.status==='PASS'&&own(item,'reviewer')&&value(item.reviewer)&&own(item,'evidence')&&value(item.evidence);}
 const status=Object.values(checks).every(Boolean)?'PASS':'FAIL';
 return {status,checks,publication_authorized:status==='PASS',legal_missing:legal?.missing??null};
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 try{
  if(process.argv.length!==4)throw Error('Usage: public-release-gate.mjs SHA PRIVATE_RECORD.json');
  const record=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
  const result=validate(record,process.argv[2]);console.log(JSON.stringify(result,null,2));if(result.status!=='PASS')process.exitCode=1;
 }catch{console.error('FAIL: invalid or missing private approval record');process.exitCode=1;}
}
