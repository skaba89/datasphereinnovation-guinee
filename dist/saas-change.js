// Changement d’offre en cours d’abonnement : utilise api(), token, option() et loadSubscriptions() de crm.js.
function subscriptionChange(item,box){
 if(item.status!=='ACTIF'||!item.lifecycle.actions.includes('RESILIATION'))return;
 const node=(tag,text='')=>{const n=document.createElement(tag);n.textContent=text;return n};
 const button=node('button','Changer d’offre'),panel=node('div');button.type='button';button.setAttribute('aria-expanded','false');panel.hidden=true;box.append(button,panel);
 const path='crm/saas-subscriptions/'+encodeURIComponent(item.id)+'/change';
 button.onclick=async()=>{
  panel.hidden=!panel.hidden;button.setAttribute('aria-expanded',String(!panel.hidden));if(panel.hidden)return;
  const session=token;panel.replaceChildren(node('p','Chargement…'));
  try{
   const d=await api(path);if(token!==session||!box.isConnected)return;
   const why=d.blocked||(!d.offers.length?'Aucune offre acceptée disponible. Créez une offre pour la même opportunité, la même solution et la même devise, puis faites-la accepter.':!d.boundaries.length?'Aucune fin de période disponible avant la fin du contrat.':'');
   if(why){panel.replaceChildren(node('p',why));return}
   const form=node('form'),status=node('p'),save=node('button','Enregistrer le changement');form.className='editor';status.setAttribute('role','status');
   const field=(text,input)=>{const label=node('label',text);input.required=true;label.append(input);form.append(label);return input};
   const offer=field('Nouvelle offre',node('select'));for(const o of d.offers)offer.append(option(o.id,o.title+' · MRR '+o.mrr+' '+o.currency));
   const effective=field('Date d’effet (fin d’une période)',node('select'));for(const day of d.boundaries)effective.append(option(day,day));
   const end=field('Fin du nouvel engagement (exclue)',node('input'));end.type='date';end.value=d.ends_on;
   const reference=field('Référence de l’avenant',node('input'));reference.maxLength=500;
   const evidence=field('Justificatif de l’accord du client',node('textarea'));evidence.maxLength=1000;
   form.append(node('p','L’offre actuelle (MRR '+d.mrr+') s’arrête à la date d’effet et la nouvelle prend la suite. Aucune facture, aucun remboursement ni e-mail n’est créé.'),save,status);
   form.onsubmit=async e=>{
    e.preventDefault();if(token!==session||!confirm('Confirmer ce changement d’offre ?'))return;save.disabled=true;
    try{await api(path,{method:'POST',body:JSON.stringify({version:d.version,offer_id:offer.value,effective_on:effective.value,ends_on:end.value,reference:reference.value,evidence:evidence.value})});
     if(token===session){await Promise.all([loadSubscriptions(),loadCommercial()]);subscriptionNotice.textContent='Changement d’offre enregistré.'}}
    catch(x){if(token===session&&box.isConnected){status.textContent=x.message;save.disabled=false}}};
   panel.replaceChildren(form);offer.focus();
  }catch(x){if(token===session&&box.isConnected)panel.replaceChildren(node('p',x.message))}};
}
