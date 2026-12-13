// V295: acquisition cockpit. Reuses crm.js globals (api, token); read-only, text nodes only.
(()=>{
 const $=id=>document.getElementById(id),preset=$('acquisition-preset'),from=$('acquisition-from'),to=$('acquisition-to');
 const form=$('acquisition-filter'),status=$('acquisition-status'),retry=$('acquisition-retry'),results=$('acquisition-results');
 let epoch=0,loaded=false;
 const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n};
 const number=n=>n.toLocaleString('fr-FR');
 const percent=r=>r.percent===null?'Non calculable':number(r.percent)+' %';
 const day=offset=>{const d=new Date();d.setUTCDate(d.getUTCDate()-offset);return d.toISOString().slice(0,10)};
 function applyPreset(){if(!preset.value)return;from.value=day(Number(preset.value)-1);to.value=day(0)}
 function table(caption,headers,rows){
  const wrap=el('div','table-wrap'+(headers.length<4?' acquisition-compact':'')),t=el('table'),head=t.createTHead().insertRow(),body=t.createTBody();
  wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label',caption);
  for(const h of headers){const th=el('th','',h);th.scope='col';head.append(th)}
  for(const row of rows){const tr=body.insertRow();for(const value of row)tr.append(el('td','',String(value)))}
  wrap.append(t);return wrap;
 }
 function block(title,...nodes){const b=el('div','acquisition-block');b.append(el('h3','',title),...nodes);return b}
 const muted=text=>el('p','muted',text);
 function render(d){
  const cards=el('dl','acquisition-cards');
  for(const c of d.counts){const box=el('div','acquisition-card');box.append(el('dt','',c.label),el('dd','acquisition-value',number(c.value)),el('dd','acquisition-definition',c.definition));cards.append(box)}
  const groups=items=>items.map(x=>[x.label,number(x.requests),number(x.prospects),number(x.qualified),number(x.contracts),number(x.lost)]);
  const columns=label=>[label,'Demandes','Prospects créés','Qualifiés','Contrat signé','Perdus'];
  const delay=d.delay.median_hours===null?'Médiane non calculable : aucune demande traitée.':'Médiane : '+number(d.delay.median_hours)+' h sur '+number(d.delay.treated)+' demande(s) traitée(s).';
  results.replaceChildren(cards,
   muted(number(d.attached_requests)+' demande(s) rattachée(s) à une opportunité déjà ouverte. '+number(d.applications_excluded)+' candidature(s) spontanée(s) exclue(s) de tous les calculs.'),
   block('Taux de conversion',table('Taux de conversion',['Indicateur','Taux','Calcul','Définition'],d.rates.map(r=>[r.label,percent(r),number(r.numerator)+' sur '+number(r.denominator),r.definition]))),
   block('Délai de traitement',el('p','',delay+' Sans traitement : '+number(d.delay.untreated)+'.'),muted(d.delay.definition)),
   block('Origine des demandes',table('Origine des demandes',['Canal d’entrée','Demandes'],d.origin.items.map(x=>[x.label,number(x.requests)])),muted(d.origin.definition+' Opportunités saisies directement dans le CRM pendant la période, hors cohorte : '+number(d.origin.manual_opportunities)+'.')),
   block('Par besoin',table('Répartition par besoin',columns('Besoin'),groups(d.by_need))),
   block('Par secteur',table('Répartition par secteur',columns('Secteur'),groups(d.by_sector.items)),muted(d.by_sector.definition)),
   block('Montant des contrats signés',d.signed_amounts.length?table('Contrats signés par devise',['Devise','Contrats','Montant des devis signés'],d.signed_amounts.map(a=>[a.currency,number(a.contracts),a.amount])):el('p','','Aucun contrat signé pour cette cohorte.'),muted('Chaque devise est présentée séparément, sans conversion ni total commun.')));
 }
 async function load(){
  const current=++epoch,session=token;if(!session)return;
  loaded=true;retry.hidden=true;results.replaceChildren();results.setAttribute('aria-busy','true');status.textContent='Chargement des indicateurs…';
  try{
   const d=await api('crm/acquisition?'+new URLSearchParams({from:from.value,to:to.value}));
   if(current!==epoch||token!==session)return;
   const received=d.counts[0].value,span='du '+d.period.from+' au '+d.period.to+' (UTC)';
   if(received)render(d);
   else results.replaceChildren(muted('Aucun taux n’est calculé sans demande. '+number(d.applications_excluded)+' candidature(s) spontanée(s) exclue(s) ; '+number(d.origin.manual_opportunities)+' opportunité(s) saisie(s) directement dans le CRM.'));
   status.textContent=received?number(received)+' demande(s) reçue(s) '+span+'.':'Aucune demande commerciale reçue '+span+'.';
  }catch(e){if(current===epoch){status.textContent='Indicateurs indisponibles : '+e.message;retry.hidden=false}}
  finally{if(current===epoch)results.removeAttribute('aria-busy')}
 }
 preset.onchange=()=>{applyPreset();if(preset.value)load();else from.focus()};
 for(const input of [from,to])input.oninput=()=>{preset.value=''};
 form.onsubmit=e=>{e.preventDefault();load()};retry.onclick=load;applyPreset();
 // crm.js re-renders #counts after each load and empties it on logout: load once per session, clear on logout.
 new MutationObserver(()=>{
  if(!token){epoch++;loaded=false;results.replaceChildren();status.textContent='';retry.hidden=true}
  else if(!loaded)load();
 }).observe($('counts'),{childList:true});
})();
