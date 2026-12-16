import assert from 'node:assert/strict';
import {requireGovernance,dashboardHtml,dimensions} from './build-portfolio-dashboard.mjs';
import {portfolioGovernance} from './portfolio-governance.mjs';
import {productApprovals} from './product-approvals.mjs';

const rows=requireGovernance();
assert.equal(rows.length,11);
// No product meets every criterion today: all NO-GO, none approved, no invented approver.
for(const r of rows){assert.equal(r.decision,'NO-GO publication');assert.equal(r.approbateur,'');assert(!productApprovals[r.slug].approved);}
// FretSignal and DossierGO stay internal, in development.
for(const s of ['logistiq-360-africa','tender360-africa'])assert(/En développement/.test(rows.find(r=>r.slug===s).statut)&&productApprovals[s].availability==='development');
// Security details never reach the public repository.
assert(!/alerte|alert|Dependabot|CVE|vulnérab/i.test(JSON.stringify(portfolioGovernance)));
// The rules hold: a changed score or a GO without evidence is refused.
const clone=()=>structuredClone(portfolioGovernance);
for(const mutate of [r=>{r[0].score+=1;},r=>{r[0].decision='GO publication';},r=>{r[0].approbateur='Moussa KABA';},r=>{r[0].criteres.securite='ok';},r=>{r.pop();},r=>{r[0].derniere_verification='';}]){
 const c=clone();mutate(c);assert.throws(()=>requireGovernance(c));
}
const html=dashboardHtml();
for(const [,label] of dimensions)assert(html.includes(label));
assert(html.includes('Moussa KABA, Sekouna KABA'));
console.log('PASS: portfolio governance, '+rows.length+' products, all NO-GO with evidence');
