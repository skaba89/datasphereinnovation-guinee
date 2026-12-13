// Lots de créances pour Kora Finance : utilise api(), token et notice de billing.js. Aucun envoi réseau vers Kora.
addEventListener('DOMContentLoaded',()=>{
 const node=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n};
 const states={PREPARE:'Préparé, à approuver',APPROUVE:'Approuvé et signé',REJETE:'Rejeté'};
 const gaps={EMPREINTE:'empreinte différente',MANQUANT:'créance absente de l’accusé',INCONNU:'créance inconnue du lot',DEVISE:'devise différente',MONTANT:'montant différent',SOLDE:'solde différent'};
 const section=node('section'),prepare=node('button','Préparer un lot'),status=node('p'),key=node('p'),rows=node('div'),prev=node('button','Précédent'),next=node('button','Suivant'),label=node('span'),pager=node('div');
 let current=1,sequence=0;
 section.id='kora';section.className='workflow-section';prepare.hidden=true;rows.id='kora-rows';status.setAttribute('role','status');key.id='kora-key';pager.className='toolbar';prepare.type=prev.type=next.type='button';pager.append(prev,label,next);
 section.append(node('h2','Transmission à Kora Finance'),node('p','Aucune donnée n’est envoyée à Kora depuis cet écran. Un lot est préparé, approuvé par une autre personne, puis téléchargé et remis à la main. Kora n’importe pas encore ce format. Créances de mission uniquement, hors abonnements SaaS ; ce n’est pas une facture légale.'),key,prepare,status,rows,pager);
 $('workspace').append(section);const link=node('a','Kora Finance');link.href='#kora';document.querySelector('.workflow-nav').append(link);
 const act=(button,work)=>async e=>{e?.preventDefault();button.disabled=true;try{status.textContent=await work(e)}catch(x){status.textContent=x.message}finally{button.disabled=false}};
 function decision(item,box){
  const f=node('form'),reason=node('input');reason.required=true;reason.maxLength=500;reason.placeholder='Contrôle effectué';reason.setAttribute('aria-label','Motif de la décision sur le lot');f.append(reason);
  for(const [value,text] of [['APPROUVE','Approuver et signer'],['REJETE','Rejeter']]){const b=node('button',text);b.value=value;f.append(b)}
  f.onsubmit=async e=>{e.preventDefault();const choice=e.submitter?.value||'REJETE';try{await api('billing/kora-batches/'+item.id+'/decision','POST',{decision:choice,reason:reason.value});await list();status.textContent=choice==='APPROUVE'?'Lot approuvé et signé. Il n’a pas été transmis.':'Lot rejeté.'}catch(x){status.textContent=x.message}};box.append(f)}
 function approved(item,box){
  const get=node('button','Télécharger le lot signé');get.type='button';get.onclick=act(get,async()=>{const r=await fetch('/api/admin/billing/kora-batches/'+item.id+'/file',{headers:{Authorization:'Bearer '+token}});if(!r.ok)throw Error((await r.json()).error);const url=URL.createObjectURL(await r.blob()),a=node('a');a.href=url;a.download='dsig-kora-'+item.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url));return 'Lot téléchargé. Remettez-le à Kora par un canal sûr.'});
  const f=node('form'),l=node('label','Accusé de Kora (JSON)'),file=node('input'),send=node('button','Rapprocher l’accusé');file.type='file';file.accept='.json,application/json';file.required=true;l.append(file);f.append(l,send);
  f.onsubmit=act(send,async()=>{let data;try{data=JSON.parse(await file.files[0].text())}catch{throw Error('Fichier JSON illisible.')}const d=await api('billing/kora-batches/'+item.id+'/receipt','POST',data);await list();return d.result==='CONFORME'?'Accusé conforme au lot.':d.gap_count+' écart(s) avec le lot.'});box.append(get,f)}
 async function list(){
  const mine=++sequence,session=token;if(!token)return;const d=await api('billing/kora-batches?page='+current);if(mine!==sequence||token!==session)return;
  prepare.hidden=!d.can_write||!!d.problem;key.textContent=d.problem||(d.signing_ready?'':'Clé de signature non configurée : un lot peut être préparé, pas approuvé.');
  rows.replaceChildren();if(!d.items.length)rows.append(node('p','Aucun lot préparé.'));
  for(const x of d.items){const box=node('details');box.open=x.can_decide;box.append(node('summary',states[x.state]+' · '+x.items+' créance(s) · '+x.created_at+' UTC'));
   box.append(node('p','Identifiant de suivi : '+x.id+' · Empreinte : '+x.sha256.slice(0,16)+'… · Préparé par '+x.author+' · Non transmis par DSIG'));
   if(!x.current)box.append(node('p','Les créances ont changé depuis la préparation de ce lot.'));
   if(x.reviewer)box.append(node('p','Décision de '+x.reviewer+' le '+x.decided_at+' UTC : '+x.reason));
   for(const r of x.receipts){box.append(node('p','Accusé rapproché le '+r.created_at+' UTC par '+r.actor+' : '+(r.result==='CONFORME'?'conforme':r.gap_count+' écart(s)')));if(r.gaps.length){const ul=node('ul');for(const g of r.gaps)ul.append(node('li',(g.reference?g.reference+' : ':'')+gaps[g.kind]+(g.expected?', attendu '+g.expected:'')+(g.received?', reçu '+g.received:'')));box.append(ul)}}
   if(x.can_decide)decision(x,box);else if(x.state==='PREPARE')box.append(node('p','Une autre personne de la finance, connectée avec son propre compte, doit décider ce lot.'));
   if(x.state==='APPROUVE'&&d.can_write)approved(x,box);rows.append(box)}
  label.textContent=' Page '+current+' · '+d.total+' lot(s) ';prev.disabled=current===1;next.disabled=current*d.page_size>=d.total}
 const reload=()=>list().catch(e=>{status.textContent=e.message});
 prev.onclick=()=>{current--;reload()};next.onclick=()=>{current++;reload()};
 prepare.onclick=act(prepare,async()=>{const d=await api('billing/kora-batches','POST',{action:'PREPARER'});current=1;await list();return d.existing?'Ce contenu a déjà un lot : aucun doublon créé.':'Lot préparé. Une autre personne doit l’approuver.'});
 new MutationObserver(()=>{if($('workspace').hidden){sequence++;current=1;prepare.hidden=true;rows.replaceChildren();key.textContent=label.textContent=status.textContent=''}else reload()}).observe($('workspace'),{attributes:true,attributeFilter:['hidden']});
});
