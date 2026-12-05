import assert from 'node:assert/strict';
import fs from 'node:fs';
import {required,validate} from './public-release-gate.mjs';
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

console.log('PASS: public release gate, approval required, revision-bound and legal identity blocking');
