// V371: centralised portfolio dashboard (internal, never part of the public export).
// Joins the verified governance state (portfolio-governance.mjs) and the publication records (product-approvals.mjs).
// Usage: node scripts/build-portfolio-dashboard.mjs OUTPUT.html
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {products} from './product-content.mjs';
import {productApprovals,availabilityLabels,missingCriteria,authorisedApprovers,publicationCriteria} from './product-approvals.mjs';
import {portfolioGovernance} from './portfolio-governance.mjs';

export const dimensions=[['disponibilite','Disponibilité'],['fonctionnelle','Maturité fonctionnelle'],['technique','Maturité technique'],['securite','Sécurité'],['captures','Captures authentiques'],['statut_commercial','Préparation commerciale']];
const states=['rempli','partiel','manquant'];
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
export function requireGovernance(rows=portfolioGovernance){
 const slugs=products.map(p=>p.slug).sort().join();
 if(rows.map(r=>r.slug).sort().join()!==slugs)throw Error('Governance must list every catalogue product exactly once');
 for(const r of rows){
  for(const [k] of dimensions)if(!states.includes(r.criteres[k]))throw Error('Invalid state '+k+': '+r.slug);
  const score=Math.round(dimensions.reduce((s,[k])=>s+({rempli:1,partiel:.5,manquant:0})[r.criteres[k]],0)/6*100);
  if(score!==r.score)throw Error('Score does not follow its rule: '+r.slug);
  const complete=dimensions.every(([k])=>r.criteres[k]==='rempli');
  // GO only when every criterion is met AND the publication record is approved by an authorised manager.
  const record=productApprovals[r.slug],go=complete&&record.approved;
  if(r.decision!==(go?'GO publication':'NO-GO publication'))throw Error('Decision inconsistent with evidence: '+r.slug);
  if(r.approbateur!==(record.approved?record.approver:''))throw Error('Approver differs from the publication record: '+r.slug);
  if(!/^\d{4}-\d{2}-\d{2}$/.test(r.derniere_verification))throw Error('Missing verification date: '+r.slug);
 }
 return rows;
}
export function dashboardHtml(rows=requireGovernance()){
 const cell=s=>'<td class="'+s+'">'+({rempli:'Rempli',partiel:'Partiel',manquant:'Manquant'})[s]+'</td>';
 const body=[...rows].sort((a,b)=>a.ordre-b.ordre).map(r=>{const rec=productApprovals[r.slug],miss=missingCriteria(rec);
  return '<tr><th>'+r.ordre+'. '+esc(r.produit)+'<small>'+esc(r.depot)+'</small></th>'+dimensions.map(([k])=>cell(r.criteres[k])).join('')+
  '<td>'+esc(availabilityLabels[rec.availability].fr)+'</td><td class="num">'+r.score+'</td><td>'+esc(r.decision)+'</td><td>'+esc(rec.approved?rec.approver:'—')+'</td>'+
  '<td>'+(rec.history.length?rec.history.map(h=>esc(h.date+' · '+h.event)).join('<br>'):'—')+'</td><td>'+esc(r.derniere_verification)+'</td></tr>'+
  '<tr class="detail"><td colspan="13">'+dimensions.map(([k,l])=>'<b>'+l+' :</b> '+esc(r.constats[k])).join(' · ')+(r.note?' · <b>Note :</b> '+esc(r.note):'')+' · <b>Manque pour publier :</b> '+esc(miss.join(', '))+'</td></tr>';}).join('');
 return '<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pilotage du portefeuille DSIG</title><style>body{font:14px/1.45 system-ui,sans-serif;margin:24px;color:#250538}h1{font-size:26px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5def0;padding:6px 8px;vertical-align:top;text-align:left}th small{display:block;font-weight:400;color:#6b5f80}.rempli{background:#e3f4e8}.partiel{background:#fff3d6}.manquant{background:#fbe4e4}.num{text-align:right;font-weight:700}.detail td{font-size:12px;color:#4a3d60;background:#faf8fd}</style></head><body><h1>Pilotage du portefeuille DSIG</h1><p>Critères de publication : '+publicationCriteria.map(c=>esc(c.fr)).join(', ')+'. Approbateurs habilités : '+esc(authorisedApprovers.join(', '))+'. Score = (rempli + ½ partiel) / 6.</p><table><thead><tr><th>Produit</th>'+dimensions.map(([,l])=>'<th>'+l+'</th>').join('')+'<th>Statut</th><th>Score</th><th>Décision</th><th>Approbateur</th><th>Historique</th><th>Vérifié le</th></tr></thead><tbody>'+body+'</tbody></table></body></html>';
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 if(!process.argv[2])throw Error('Usage: node scripts/build-portfolio-dashboard.mjs OUTPUT.html');
 fs.writeFileSync(process.argv[2],dashboardHtml());console.log('Dashboard: '+portfolioGovernance.length+' products');
}
