// Human publication gate for the product catalogue, one record per product.
// Only the owner decides: set approved:true with the approver's name and the decision date (YYYY-MM-DD),
// after collecting the evidence listed in docs/SAAS_CATALOG_EVIDENCE_MATRIX.md.
// A record never derives from a repository, a mockup or a URL. Unapproved products are not exported.
import {products} from './product-content.mjs';
export const availabilityLabels=Object.freeze({
 unverified:{fr:'Non vérifiée, à confirmer par DSIG',en:'Not verified, to be confirmed by DSIG'},
 development:{fr:'En développement',en:'In development'},
 'private-acceptance':{fr:'En recette privée',en:'In private acceptance testing'},
 'authorised-pilot':{fr:'Pilote autorisé',en:'Authorised pilot'},
 available:{fr:'Disponible commercialement',en:'Commercially available'}
});
// Controlled publication workflow (V368), for the whole portfolio. A product is published only when every
// mandatory criterion below is recorded (who, when, evidence), the commercial status allows it, and a DSIG
// manager listed in authorisedApprovers signs it. Every step is also written to the record history.
// Nothing here may be invented: no approver, acceptance instance, client reference or feature.
export const publicationCriteria=Object.freeze([
 ['availability_verified','Disponibilité réelle vérifiée (instance joignable constatée)'],
 ['functional_qualification','Qualification fonctionnelle'],
 ['technical_qualification','Qualification technique'],
 ['security_validation','Validation de la sécurité'],
 ['authentic_screenshots','Captures authentiques des interfaces'],
 ['commercial_status','Validation du statut commercial']
].map(([id,fr])=>Object.freeze({id,fr})));
const criterionIds=publicationCriteria.map(c=>c.id);
// Statuses under which a product may be published (and sold). unverified and development stay internal.
export const publishableAvailability=Object.freeze(['private-acceptance','authorised-pilot','available']);
// DSIG managers authorised to approve a publication, designated by the owner on 15 Dec 2026 (V369):
// Moussa KABA (gérant, représentant légal) and Sekouna KABA (directeur de la publication), see legal-content.mjs.
// Being listed allows approving; it publishes nothing by itself: every criterion is still required.
export const authorisedApprovers=Object.freeze(['Moussa KABA','Sekouna KABA']);
const historyEvents=Object.freeze([...criterionIds,'status','approval','revocation']);
const emptyChecks=()=>Object.fromEntries(criterionIds.map(id=>[id,null]));
const pending=(patch={})=>({approved:false,approver:'',date:'',availability:'unverified',checks:emptyChecks(),history:[],...patch});
// Owner decision of 15 Dec 2026: kept in the internal catalogue, in development, not published, not for sale.
const ownerDecision={date:'2026-12-15',by:'Propriétaire du projet (compte GitHub skaba89)',event:'status',detail:'En développement : conservé au référentiel interne, non publié, non commercialisable. Familles de solutions maintenues sur le site.'};
export const productApprovals={
 'kora-finance':pending(),
 'gestion-scolaire-pro':pending(),
 'minefleet-360':pending(),
 makitiplus:pending(),
 guineacare:pending(),
 'agri360-africa':pending(),
 'logistiq-360-africa':pending({availability:'development',history:[ownerDecision]}),
 'tender360-africa':pending({availability:'development',history:[ownerDecision]}),
 'coderoute-guinee':pending(),
 'rights360-africa':pending(),
 'adressage-intelligent':pending()
};
const keys=Object.keys(pending()).sort().join();
const named=value=>typeof value==='string'&&value.trim()===value&&value.length>=3&&!/^(?:todo|tbd|pending|example|placeholder|[aà] confirmer|non validé)$/i.test(value);
function pastDate(value){
 if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value))return false;
 const time=Date.parse(value+'T00:00:00Z');
 return Number.isFinite(time)&&new Date(time).toISOString().slice(0,10)===value&&time<=Date.now();
}
const plain=(v,k)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join()===k.slice().sort().join();
const screenshot=f=>typeof f==='string'&&/^assets\/products\/[a-z0-9-]+\/[a-z0-9._-]+\.(?:png|webp|jpe?g)$/.test(f);
function checkCriterion(slug,id,c,availability){
 if(c===null)return;
 const extra=id==='authentic_screenshots'?['files']:id==='commercial_status'?['status']:[];
 if(!plain(c,['by','date','evidence',...extra])||!named(c.by)||!pastDate(c.date)||!named(c.evidence))throw Error('Invalid publication criterion '+id+': '+slug);
 if(id==='authentic_screenshots'&&(!Array.isArray(c.files)||!c.files.length||!c.files.every(f=>screenshot(f)&&f.startsWith('assets/products/'+slug+'/'))))throw Error('Screenshots must be files of the product: '+slug);
 if(id==='commercial_status'&&c.status!==availability)throw Error('Validated commercial status differs from the record: '+slug);
}
// What is still missing before a product may be published (empty list: publishable).
export function missingCriteria(record,approvers=authorisedApprovers){
 const missing=criterionIds.filter(id=>record.checks[id]===null);
 if(!publishableAvailability.includes(record.availability))missing.push('publishable_status');
 if(!approvers.includes(record.approver))missing.push('authorised_approver');
 return missing;
}
export function requireProductApprovals(records,{approvers=authorisedApprovers}={}){
 if(records===null||typeof records!=='object'||Array.isArray(records))throw Error('Invalid product approvals');
 if(!Array.isArray(approvers)||!approvers.every(named))throw Error('Invalid authorised approvers');
 const slugs=products.map(product=>product.slug);
 if(Object.keys(records).sort().join()!==[...slugs].sort().join())throw Error('Product approvals must list every product exactly once');
 for(const slug of slugs){
  const record=records[slug];
  if(record===null||typeof record!=='object'||Object.keys(record).sort().join()!==keys||typeof record.approved!=='boolean'||!Object.hasOwn(availabilityLabels,record.availability))throw Error('Invalid approval record: '+slug);
  if(!plain(record.checks,criterionIds))throw Error('Invalid publication criteria: '+slug);
  for(const id of criterionIds)checkCriterion(slug,id,record.checks[id],record.availability);
  if(!Array.isArray(record.history))throw Error('Invalid history: '+slug);
  let previous='';
  for(const h of record.history){
   if(!plain(h,['date','by','event','detail'])||!pastDate(h.date)||!named(h.by)||!historyEvents.includes(h.event)||!named(h.detail))throw Error('Invalid history entry: '+slug);
   if(h.date<previous)throw Error('History must be in date order: '+slug);
   previous=h.date;
  }
  // Every recorded criterion is traced in the history, by the same person on the same day.
  for(const id of criterionIds){const c=record.checks[id];if(c&&!record.history.some(h=>h.event===id&&h.by===c.by&&h.date===c.date))throw Error('Criterion not traced in history: '+id+' '+slug);}
  if(record.approved){
   if(!named(record.approver))throw Error('Product approved without a named approver: '+slug);
   if(!pastDate(record.date))throw Error('Product approved without a valid decision date: '+slug);
   if(!approvers.includes(record.approver))throw Error('Approver is not an authorised DSIG manager: '+slug);
   const missing=missingCriteria(record,approvers);
   if(missing.length)throw Error('Product approved before mandatory criteria ('+missing.join(', ')+'): '+slug);
   if(criterionIds.some(id=>record.checks[id].date>record.date))throw Error('Approval dated before a criterion: '+slug);
   const signed=record.history.findLastIndex(h=>h.event==='approval'&&h.by===record.approver&&h.date===record.date);
   if(signed<0)throw Error('Approval not traced in history: '+slug);
   // The approval comes after every criterion it relies on, never before.
   if(criterionIds.some(id=>record.history.findLastIndex(h=>h.event===id)>signed))throw Error('Approval recorded before a criterion: '+slug);
   if(record.history.slice(signed+1).some(h=>h.event==='revocation'))throw Error('Approval revoked: '+slug);
  }else if(record.approver!==''||record.date!=='')throw Error('Incomplete approval record: '+slug);
 }
 return records;
}

// Workflow report: node scripts/product-approvals.mjs
if(process.argv[1]&&import.meta.url===new URL('file://'+process.argv[1]).href){
 requireProductApprovals(productApprovals);
 for(const p of products){const r=productApprovals[p.slug],m=missingCriteria(r);
  console.log([p.slug.padEnd(24),(r.approved?'PUBLIÉ':'non publié').padEnd(11),availabilityLabels[r.availability].fr.padEnd(36),m.length?'manque : '+m.join(', '):'complet'].join(' '));}
 console.log('Approbateurs habilités : '+(authorisedApprovers.length?authorisedApprovers.join(', '):'aucun désigné'));
}
