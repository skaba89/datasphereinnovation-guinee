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
const pending=()=>({approved:false,approver:'',date:'',availability:'unverified'});
export const productApprovals={
 'kora-finance':pending(),
 'gestion-scolaire-pro':pending(),
 'minefleet-360':pending(),
 makitiplus:pending(),
 guineacare:pending(),
 'agri360-africa':pending(),
 'logistiq-360-africa':pending(),
 'tender360-africa':pending(),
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
export function requireProductApprovals(records){
 if(records===null||typeof records!=='object'||Array.isArray(records))throw Error('Invalid product approvals');
 const slugs=products.map(product=>product.slug);
 if(Object.keys(records).sort().join()!==[...slugs].sort().join())throw Error('Product approvals must list every product exactly once');
 for(const slug of slugs){
  const record=records[slug];
  if(record===null||typeof record!=='object'||Object.keys(record).sort().join()!==keys||typeof record.approved!=='boolean'||!Object.hasOwn(availabilityLabels,record.availability))throw Error('Invalid approval record: '+slug);
  if(record.approved){
   if(!named(record.approver))throw Error('Product approved without a named approver: '+slug);
   if(!pastDate(record.date))throw Error('Product approved without a valid decision date: '+slug);
  }else if(record.approver!==''||record.date!==''||record.availability!=='unverified')throw Error('Incomplete approval record: '+slug);
 }
 return records;
}
