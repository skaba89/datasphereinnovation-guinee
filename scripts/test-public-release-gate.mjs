import assert from 'node:assert/strict';
import fs from 'node:fs';
import {required,validate,waivable} from './public-release-gate.mjs';
import {legalReadiness} from './legal-content.mjs';
const legalOk={complete:true,missing:[]};
const sha='a'.repeat(40);
const blank=JSON.parse(fs.readFileSync(new URL('../deploy/public/release-gate.example.json',import.meta.url),'utf8'));
assert.equal(validate(blank,sha).status,'FAIL');
const valid={sha,domain:'dsig-consulting.com',email:'contact@dsig-consulting.com',gates:Object.fromEntries(required.map(key=>[key,{status:'PASS',reviewer:'Fixture reviewer',evidence:'Fixture evidence'}]))};
// All human gates PASS but repository legal identity is unconfirmed: publication must stay blocked.
const blocked=validate(valid,sha);
assert.equal(blocked.status,'FAIL');assert.equal(blocked.checks.legal_identity,false);assert.equal(blocked.publication_authorized,false);
assert.deepEqual(blocked.legal_missing,legalReadiness().missing);assert(blocked.legal_missing.includes('applicable_law'));
assert.equal(validate(valid,sha,{complete:false,missing:['nif']}).status,'FAIL');
assert.equal(validate(valid,sha,null).status,'FAIL');
assert.equal(validate(valid,sha,legalOk).status,'PASS');
for(const key of required){const broken=structuredClone(valid);delete broken.gates[key];assert.equal(validate(broken,sha,legalOk).status,'FAIL');}
for(const patch of [{sha:'b'.repeat(40)},{email:'test@dsig-consulting.com'},{email:'contact@datasphere-innovation.net'},{email:'contact@example.invalid'},{domain:'rec.dsig-consulting.com'}])assert.equal(validate({...valid,...patch},sha,legalOk).status,'FAIL');
const broken=structuredClone(valid);broken.gates.owner_approval.evidence='TODO';assert.equal(validate(broken,sha,legalOk).status,'FAIL');
const nonStringSha=['a'.repeat(40)];
assert.equal(validate({...valid,sha:nonStringSha},nonStringSha,legalOk).status,'FAIL');
assert.equal(validate(Object.create(valid),sha,legalOk).status,'FAIL');
assert.equal(validate({...valid,gates:Object.create(valid.gates)},sha,legalOk).status,'FAIL');
const inherited=structuredClone(valid);inherited.gates.owner_approval=Object.create(valid.gates.owner_approval);
assert.equal(validate(inherited,sha,legalOk).status,'FAIL');
assert.equal(validate({...valid,gates:[]},sha,legalOk).status,'FAIL');

 // Reject every incomplete or malformed reviewer record, not only missing gates.
for(const key of required){
 for(const item of [null,[],{}, {status:'FAIL',reviewer:'Fixture reviewer',evidence:'Fixture evidence'},
 {status:'PASS',reviewer:'   ',evidence:'Fixture evidence'},
 {status:'PASS',reviewer:'Fixture reviewer',evidence:42},
 {status:'PASS',reviewer:'pending',evidence:'Fixture evidence'}]){
  const candidate=structuredClone(valid);
  candidate.gates[key]=item;
  const result=validate(candidate,sha,legalOk);
  assert.equal(result.checks[key],false,key);
  assert.equal(result.publication_authorized,false,key);
 }
}
for(const legal of [{complete:true,missing:['supervisory_authority']},{complete:true,missing:null},{complete:'true',missing:[]}]){
 assert.equal(validate(valid,sha,legal).publication_authorized,false);
}
assert.equal(validate(valid,sha.toUpperCase(),legalOk).publication_authorized,false);

// Owner waiver (V359): explicit, dated, limited to the external legal conclusions, never shown as a validation.
const pendingLegal={complete:false,missing:[...waivable]};
const waiver={status:'ACCEPTED_BY_OWNER',fields:[...waivable],reviewer:'Fixture owner',evidence:'Fixture decision',date:'2026-12-14'};
const waivedRecord={...structuredClone(valid),legal_waiver:waiver};waivedRecord.gates.legal_privacy_review.status='WAIVED_BY_OWNER';
const accepted=validate(waivedRecord,sha,pendingLegal);
assert.equal(accepted.status,'PASS');assert.deepEqual(accepted.legal_missing,[...waivable]);assert.equal(accepted.legal_validation,'WAIVED_BY_OWNER_EXTERNAL_ADVICE_PENDING');
assert.equal(validate(valid,sha,legalOk).legal_validation,'CONFIRMED');
assert.equal(validate(waivedRecord,sha).status,'PASS','the repository currently lacks only waivable fields');
for(const patch of [{status:'PASS'},{fields:['applicable_law']},{fields:[...waivable,'nif']},{fields:['applicable_law','applicable_law']},{fields:'applicable_law'},{reviewer:''},{reviewer:'todo'},{evidence:' '},{date:'14/12/2026'},{date:null}])
 assert.equal(validate({...waivedRecord,legal_waiver:{...waiver,...patch}},sha,pendingLegal).publication_authorized,false,JSON.stringify(patch));
for(const missing of [['nif'],[...waivable,'nif'],[],null])assert.equal(validate({...waivedRecord,legal_waiver:{...waiver,fields:missing}},sha,{complete:false,missing}).publication_authorized,false);
for(const key of required.filter(k=>k!=='legal_privacy_review')){const c=structuredClone(waivedRecord);c.gates[key].status='WAIVED_BY_OWNER';assert.equal(validate(c,sha,pendingLegal).publication_authorized,false,key);}
{const c=structuredClone(waivedRecord);delete c.legal_waiver;assert.equal(validate(c,sha,pendingLegal).publication_authorized,false);assert.equal(validate(c,sha,legalOk).publication_authorized,false);}
assert.equal(validate({...waivedRecord,legal_waiver:Object.create(waiver)},sha,pendingLegal).publication_authorized,false);

console.log('PASS: public release gate, approval required, revision-bound, legal identity blocking unless waived by the owner');
