import assert from 'node:assert/strict';
import {compareMailProvider,providers} from './check-public-mail-provider.mjs';
import {legalFields} from './legal-content.mjs';
const status=(declared,...hosts)=>compareMailProvider(declared,hosts.map(exchange=>({exchange,priority:10}))).status;
assert(Object.hasOwn(providers,legalFields.find(f=>f.id==='email_provider').value),'published provider must be verifiable');
assert.equal(status('IONOS','mx00.ionos.fr','mx01.ionos.fr.'),'PASS');
assert.equal(status('LWS','mail46.lwspanel.com'),'PASS');
for(const bad of [['IONOS'],['IONOS','mail46.lwspanel.com'],['IONOS','mx00.ionos.fr','mail46.lwspanel.com'],['IONOS','ionos.fr.example.com'],['LWS','notlwspanel.com'],[null,'mx00.ionos.fr'],['toString','mx00.ionos.fr']])assert.equal(status(...bad),'FAIL',bad.join());
console.log('PASS: published email provider compared with MX records');
