// Relevés Mobile Money : utilise api(), token et load() de billing.js. Importer n’enregistre aucun encaissement.
addEventListener('DOMContentLoaded',()=>{
 const node=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n};
 const providers={ORANGE_MONEY:'Orange Money',MTN_MOMO:'MTN MoMo',OTHER:'Autre opérateur'};
 const states={A_VALIDER:'À valider',ECART:'Écart',DOUBLON:'Doublon',ENREGISTRE:'Encaissé',REJETE:'Rejeté'};
 const details={FACTURE_INCONNUE:'aucune créance ne porte cette référence',DEVISE_DIFFERENTE:'devise différente de la créance',SUPERIEUR_AU_SOLDE:'montant supérieur au solde',MEME_RELEVE:'déjà présent dans ce relevé',DEJA_IMPORTE:'déjà importé',DEJA_ENCAISSE:'déjà encaissé'};
 const section=node('section'),form=node('form'),status=node('p'),rows=node('div'),filter=node('select'),prev=node('button','Précédent'),next=node('button','Suivant'),label=node('span'),pager=node('div');
 let current=1,sequence=0;
 section.id='mobile-money';section.className='workflow-section';form.id='mobile-form';form.hidden=true;rows.id='mobile-rows';status.setAttribute('role','status');pager.className='toolbar';prev.type=next.type='button';pager.append(prev,label,next);
 const wrap=(text,input)=>{const l=node('label',text);l.append(input);return l};
 const provider=node('select'),file=node('input'),send=node('button','Importer le relevé');for(const [v,t] of Object.entries(providers))provider.append(new Option(t,v));provider.name='provider';
 file.type='file';file.accept='.csv,text/csv';file.required=true;form.append(wrap('Opérateur',provider),wrap('Relevé CSV au format DSIG',file),send);
 filter.append(new Option('Toutes les lignes',''));for(const [v,t] of Object.entries(states))filter.append(new Option(t,v));
 const template=node('a','Modèle de fichier CSV');template.download='modele-releve-mobile-money.csv';template.href='data:text/csv;charset=utf-8,'+encodeURIComponent('reference;date;montant;devise;facture\nTRANSACTION-1;2026-01-31;150000;GNF;FACTURE-1\n');
 section.append(node('h2','Relevés Mobile Money'),node('p','Aucune connexion aux opérateurs : le fichier est rempli à la main depuis votre relevé, au format DSIG (référence, date AAAA-MM-JJ, montant, devise, facture). N’y mettez aucun numéro de téléphone. Une autre personne doit valider chaque ligne pour que l’encaissement soit enregistré. Créances de mission uniquement, hors abonnements SaaS.'),template,form,status,wrap('Afficher',filter),rows,pager);
 const anchor=document.getElementById('encaissements');(anchor?.closest('section')||$('workspace').lastElementChild).after(section);const link=node('a','Mobile Money');link.href='#mobile-money';document.querySelector('.workflow-nav').append(link);
 function decision(item,box){
  const f=node('form'),reason=node('input');reason.required=true;reason.maxLength=500;reason.setAttribute('aria-label','Motif pour '+item.reference);reason.placeholder='Contrôle effectué';f.append(reason);
  for(const [value,text] of [['APPROUVE','Valider et encaisser'],['REJETE','Rejeter']]){const b=node('button',text);b.value=value;f.append(b)}
  f.onsubmit=async e=>{e.preventDefault();const choice=e.submitter?.value||'REJETE';for(const b of f.querySelectorAll('button'))b.disabled=true;
   try{await api('billing/mobile-payments/'+item.id+'/decision','POST',{decision:choice,reason:reason.value});await list();status.textContent=choice==='APPROUVE'?'Encaissement enregistré.':'Ligne rejetée.';safe(load)}catch(x){status.textContent=x.message;for(const b of f.querySelectorAll('button'))b.disabled=false}};
  box.append(f)}
 async function list(){
  const mine=++sequence,session=token;if(!token)return;const d=await api('billing/mobile-payments?'+new URLSearchParams({page:current,state:filter.value}));if(mine!==sequence||token!==session)return;
  form.hidden=!d.can_write;rows.replaceChildren();if(!d.items.length)rows.append(node('p','Aucune ligne.'));
  for(const x of d.items){const box=node('details');box.open=x.can_decide;
   box.append(node('summary',states[x.state]+(x.detail?' ('+details[x.detail]+')':'')+' · '+x.reference+' · '+x.amount+' '+x.currency+' · '+x.paid_date));
   box.append(node('p',providers[x.provider]+' · '+(x.invoice_reference?'Créance '+x.invoice_reference+', solde actuel '+x.balance+' '+x.currency+(x.partial?' · paiement partiel':''):'Sans créance rapprochée')+' · Ligne '+x.line+' importée par '+x.importer+' le '+x.created_at+' UTC'));
   if(x.reviewer)box.append(node('p','Décision de '+x.reviewer+' le '+x.decided_at+' UTC : '+x.reason));
   if(x.can_decide)decision(x,box);else if(x.state==='A_VALIDER')box.append(node('p','Une autre personne de la finance, connectée avec son propre compte, doit valider cette ligne.'));
   rows.append(box)}
  label.textContent=' Page '+current+' · '+d.total+' ligne(s) ';prev.disabled=current===1;next.disabled=current*d.page_size>=d.total}
 const reload=()=>list().catch(e=>{status.textContent=e.message});
 prev.onclick=()=>{current--;reload()};next.onclick=()=>{current++;reload()};filter.onchange=()=>{current=1;reload()};
 form.onsubmit=async e=>{e.preventDefault();send.disabled=true;try{const source=file.files[0];if(source.size>204800)throw Error('Fichier trop volumineux (200 Kio maximum).');const d=await api('billing/mobile-payments','POST',{provider:provider.value,content:await source.text()});form.reset();current=1;filter.value='';await list();status.textContent=(d.existing?'Ce relevé était déjà importé : ':'Relevé importé, aucun encaissement enregistré : ')+Object.entries(d.counts).map(([k,n])=>n+' '+states[k].toLowerCase()).join(', ')+'.'}catch(x){status.textContent=x.message}finally{send.disabled=false}};
 new MutationObserver(()=>{if($('workspace').hidden){sequence++;current=1;form.reset();form.hidden=true;rows.replaceChildren();label.textContent=status.textContent=''}else reload()}).observe($('workspace'),{attributes:true,attributeFilter:['hidden']});
});
