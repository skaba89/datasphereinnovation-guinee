// Grille tarifaire interne : utilise api(), token, option(), saasForm et saasProduct de crm.js.
const priceStates={PROPOSEE:'Proposé, à valider',VALIDEE:'Validé',REFUSEE:'Refusé',RETIREE:'Retiré'};
const priceActions={VALIDEE:'Valider',REFUSEE:'Refuser',RETIREE:'Retirer'};
const priceCycles={MONTHLY:'Mensuel',ANNUAL:'Annuel'};
function priceCheckText(check,currency){
 if(check.status==='HORS_GRILLE')return 'Grille tarifaire : aucun tarif validé pour cette solution, cette devise et cette période de facturation.';
 const l=check.line,detail=l.label+' : '+l.unit_price+' '+currency+' par unité, installation '+l.setup+', formation '+l.training;
 return check.status==='CONFORME'?'Grille tarifaire : conforme ('+detail+').':'Grille tarifaire : écart avec le tarif validé le plus proche ('+detail+').';
}
addEventListener('DOMContentLoaded',()=>{
 const node=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n};
 const section=node('section'),form=node('form'),status=node('p'),rows=node('div'),prev=node('button','Précédent'),next=node('button','Suivant'),label=node('span'),pager=node('div');
 let current=1,sequence=0;
 section.id='grille-tarifaire';section.className='workflow-section';form.id='price-form';form.className='editor';form.hidden=true;form.autocomplete='off';
 status.setAttribute('role','status');rows.id='price-rows';pager.className='pager';prev.type=next.type='button';pager.append(prev,label,next);
 const field=(name,text,choices,value)=>{const w=node('label',text),i=node(choices?'select':'input');i.name=name;i.required=true;if(choices)for(const [v,t] of Object.entries(choices))i.append(option(v,t));if(value!==undefined)i.defaultValue=value;w.append(i);form.append(w);return i};
 const product=field('product_id','Solution',{});field('label','Intitulé du tarif').maxLength=80;
 field('currency','Devise',{GNF:'GNF',EUR:'EUR',USD:'USD',XOF:'XOF'});field('cycle','Période de facturation',priceCycles);
 for(const [name,text,value] of [['unit_price','Prix HT par unité et par période'],['setup','Installation HT (une fois)','0'],['training','Formation HT (une fois)','0']]){const i=field(name,text,null,value);i.type='number';i.min=name==='unit_price'?'0.01':'0';i.max='999999999999';i.step='0.01'}
 for(const [name,text] of [['valid_from','Valable à partir du'],['valid_until','Valable jusqu’au']])field(name,text).type='date';
 const submit=node('button','Proposer ce tarif'),box=node('div');box.className='wide';box.append(submit);form.append(box);
 section.append(node('h2','Grille tarifaire SaaS HT'),node('p','Référence interne. Un tarif proposé n’est utilisable qu’après validation par un administrateur. Il n’est jamais publié ni envoyé.'),form,status,rows,pager);
 saasSection.before(section);const link=node('a','Grille tarifaire');link.href='#grille-tarifaire';document.querySelector('.workflow-nav').append(link);
 function decision(item,details){
  if(!item.actions.length)return;const f=node('form'),action=node('select'),reason=node('input'),save=node('button','Enregistrer la décision');
  action.setAttribute('aria-label','Décision sur le tarif');for(const a of item.actions)action.append(option(a,priceActions[a]));
  reason.required=true;reason.maxLength=500;reason.placeholder='Motif de la décision';reason.setAttribute('aria-label','Motif de la décision');f.append(action,reason,save);details.append(f);
  f.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{await api('crm/price-grid/'+encodeURIComponent(item.id)+'/decision',{method:'POST',body:JSON.stringify({state:item.state,action:action.value,reason:reason.value})});await loadGrid();status.textContent='Décision enregistrée.';loadSaasOffers()}catch(x){status.textContent=x.message;save.disabled=false}};
 }
 async function loadGrid(){
  const mine=++sequence,session=token;if(!token)return;const d=await api('crm/price-grid?page='+current);if(mine!==sequence||token!==session)return;
  form.hidden=!d.can_propose;rows.replaceChildren();if(!d.items.length)rows.append(node('p','Aucun tarif enregistré.'));
  for(const item of d.items){
   const details=node('details');details.append(node('summary',item.product+' · '+item.label+' · '+item.unit_price+' '+item.currency+' HT · '+priceCycles[item.cycle]+' · '+priceStates[item.state]));
   details.append(node('p','Installation : '+item.setup+' · Formation : '+item.training+' · Du '+item.valid_from+' au '+item.valid_until+' · Proposé par '+item.author));
   const list=node('ul');for(const h of item.history)list.append(node('li',h.created_at+' UTC · '+priceStates[h.state]+' · '+h.actor+(h.reason?' · '+h.reason:'')));details.append(list);
   if(item.usable){const use=node('button','Utiliser dans la simulation');use.type='button';use.onclick=()=>{for(const k of ['product_id','currency','cycle','unit_price','setup','training'])saasForm.elements[k].value=item[k];clearSaas();saasSection.scrollIntoView();saasForm.elements.quantity.focus()};details.append(use)}
   decision(item,details);rows.append(details)}
  label.textContent=' Page '+current+' · '+d.total+' tarif(s) ';prev.disabled=current===1;next.disabled=current*d.page_size>=d.total;
 }
 const reload=()=>loadGrid().catch(e=>{status.textContent=e.message});
 prev.onclick=()=>{current--;reload()};next.onclick=()=>{current++;reload()};
 form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;try{await api('crm/price-grid',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(form)))});form.reset();current=1;await loadGrid();status.textContent='Tarif proposé. Il doit être validé par un administrateur.'}catch(x){status.textContent=x.message}finally{submit.disabled=false}};
 // crm.js fills the product list after sign-in and empties it at sign-out.
 new MutationObserver(()=>{product.replaceChildren(...[...saasProduct.options].map(o=>option(o.value,o.textContent)));if(token&&saasProduct.options.length>1)reload();else{sequence++;current=1;form.reset();form.hidden=true;rows.replaceChildren();status.textContent=''}}).observe(saasProduct,{childList:true});
});
