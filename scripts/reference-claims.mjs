// References that DSIG itself may claim, kept apart from the founder's career shown on the home page.
// dsig: work contracted and delivered by DSIG. partner: work delivered through a partner company.
// Add an entry only with the written agreement of the organisation named: a claim without a named approver,
// a decision date and an evidence reference (kept outside this public repository) stops the build.
export const referenceClaims=Object.freeze({dsig:Object.freeze([]),partner:Object.freeze([])});
const fields=['name','fr','en','approver','date','evidence'].sort().join();
const text=value=>typeof value==='string'&&value.trim()===value&&value.length>=3&&!/[<>]/.test(value)&&!/^(?:todo|tbd|pending|example|[aà] confirmer)$/i.test(value);
export function requireReferenceClaims(claims){
 if(!claims||typeof claims!=='object'||Object.keys(claims).sort().join()!=='dsig,partner')throw Error('Invalid reference claims');
 for(const group of Object.values(claims)){
  if(!Array.isArray(group))throw Error('Invalid reference claims');
  for(const claim of group){
   if(!claim||typeof claim!=='object'||Object.keys(claim).sort().join()!==fields||!Object.values(claim).every(text))throw Error('Reference claim without complete approval');
   const time=Date.parse(claim.date+'T00:00:00Z');
   if(!/^\d{4}-\d{2}-\d{2}$/.test(claim.date)||!Number.isFinite(time)||time>Date.now())throw Error('Reference claim without a valid decision date');
  }
 }
 return claims;
}
// Approver and evidence are never rendered. An empty group is not shown at all.
// Rendered before the founder's section, whose notice ("not DSIG clients") must not cover these entries.
export function renderReferenceClaims(claims,lang,esc){
 const en=lang==='en',titles={dsig:en?'DSIG projects':'Réalisations DSIG',partner:en?'Assignments delivered through a partner':'Missions réalisées via un partenaire'};
 return Object.entries(titles).filter(([key])=>claims[key].length).map(([key,title])=>'<h2 class="ref-heading">'+title+'</h2><div class="ref-grid">'+claims[key].map(claim=>'<article><strong>'+esc(claim.name)+'</strong><span>'+esc(claim[lang])+'</span></article>').join('')+'</div>').join('');
}
