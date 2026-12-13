// Exigences d’un appel d’offres : repérage par règles, choix humain, matrice de conformité.
const categories={PIECE:'Pièce à fournir',TECHNIQUE:'Technique',FINANCIER:'Financier',DELAI:'Délai',ADMINISTRATIF:'Administratif'};
const reviews={A_ANALYSER:'À analyser',CONFORME:'Conforme',PARTIEL:'Partiel',NON_CONFORME:'Non conforme',SANS_OBJET:'Sans objet'};
let current=null,opener=null,matrix=[],proposals=[];
function make(tag,text=''){const e=document.createElement(tag);e.textContent=text;return e}
function tell(message){byId('requirements-notice').textContent=message}
function closeRequirements(){current=null;matrix=[];proposals=[];byId('requirements').hidden=true;byId('extract').reset();byId('proposals').hidden=true;for(const id of ['requirement-rows','requirements-summary','requirements-missing','proposal-list','inconsistencies'])byId(id).replaceChildren();tell('')}
async function openRequirements(item,button){closeRequirements();current=item;opener=button;byId('requirements-title').textContent='Exigences : '+item.title;byId('requirements').hidden=false;try{await loadMatrix();byId('requirements-title').focus();byId('requirements').scrollIntoView({block:'start'})}catch(e){tell(e.message)}}
byId('requirements-close').onclick=()=>{closeRequirements();if(opener&&opener.isConnected)opener.focus()};
async function loadMatrix(){
 const item=current,d=await api('/'+item.id+'/requirements');if(current!==item)return;
 matrix=d.items;byId('extract').hidden=!d.can_write;
 byId('requirements-summary').replaceChildren(...[['Exigences',d.summary.total],['Obligatoires',d.summary.mandatory],['À analyser',d.summary.to_review],['Conformes ou sans objet',d.summary.compliant]].map(([label,n])=>{const box=make('div');box.className='count';box.append(make('strong',n),label);return box}));
 const missing=byId('requirements-missing');missing.replaceChildren();
 for(const [title,list] of [['Pièces obligatoires manquantes',d.summary.missing_documents],['Exigences obligatoires non conformes',d.summary.blocking]])if(list.length){const ul=make('ul');ul.append(...list.map(x=>make('li',x)));missing.append(make('h3',title+' ('+list.length+')'),ul)}
 byId('requirements-export').disabled=!matrix.length;
 const body=byId('requirement-rows');body.replaceChildren();
 for(const x of matrix){
  const tr=make('tr'),first=make('td',x.label);first.append(make('small',(x.mandatory?'Obligatoire':'Facultatif')+(x.page?' · page '+x.page:'')));
  const select=make('select');select.setAttribute('aria-label','Évaluation : '+x.label);for(const [value,label] of Object.entries(reviews)){const o=make('option',label);o.value=value;select.append(o)}select.value=x.status;
  const evidence=make('textarea');evidence.rows=2;evidence.maxLength=1000;evidence.value=x.evidence;evidence.setAttribute('aria-label','Justification : '+x.label);
  const save=make('button','Valider');save.type='button';save.setAttribute('aria-label','Valider : '+x.label);
  select.disabled=evidence.disabled=!d.can_write;save.hidden=!d.can_write;
  save.onclick=async()=>{if(select.value!=='A_ANALYSER'&&!evidence.value.trim()){tell('Indiquez la justification avant de valider.');evidence.focus();return}save.disabled=true;try{await api('/requirements/'+x.id,{method:'PATCH',body:JSON.stringify({version:x.version,status:select.value,evidence:evidence.value})});await loadMatrix();tell('Évaluation enregistrée.')}catch(e){tell(e.message)}finally{save.disabled=false}};
  const proof=make('td');proof.append(evidence);if(x.reviewer)proof.append(make('small',x.reviewer+' · '+x.reviewed_at+' UTC'));
  const choice=make('td'),action=make('td');choice.append(select);action.append(save);tr.append(first,make('td',categories[x.category]),choice,proof,action);body.append(tr);
 }
 if(!matrix.length){const tr=make('tr'),td=make('td','Aucune exigence enregistrée.');td.colSpan=5;tr.append(td);body.append(tr)}
}
byId('extract').onsubmit=async e=>{
 e.preventDefault();const item=current,{pdf,text}=e.target.elements,file=pdf.files[0],go=e.target.querySelector('button');
 if(file&&text.value.trim()){tell('Choisissez le PDF ou collez le texte, pas les deux.');return}
 if(!file&&!text.value.trim()){tell('Choisissez un PDF ou collez le texte.');pdf.focus();return}
 if(file&&file.size>5*1024*1024){tell('Ce fichier dépasse 5 Mio.');return}
 tell('Analyse du document…');go.disabled=true;
 try{const content=file?{pdf:await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(Error('Fichier illisible.'));reader.readAsDataURL(file)})}:{text:text.value};
  const d=await api('/'+item.id+'/requirements/extract',{method:'POST',body:JSON.stringify(content)});if(current!==item)return;
  if(d.truncated)d.inconsistencies.unshift('Document trop long : seules les '+d.pages+' premières pages ont été lues.');
  if(d.empty_pages?.length)d.inconsistencies.unshift('Sans texte, à lire dans le document : page '+d.empty_pages.join(', ')+'.');
  proposals=d.proposals;byId('inconsistencies').replaceChildren(...d.inconsistencies.map(x=>make('li',x)));
  byId('proposal-list').replaceChildren(...proposals.map((x,i)=>{const label=make('label'),box=make('input');box.type='checkbox';box.checked=true;box.value=i;label.append(box,make('span',x.label+' — '+categories[x.category]+', '+(x.mandatory?'obligatoire':'facultatif')+(x.page?', page '+x.page:'')));return label}));
  byId('proposals').hidden=!proposals.length&&!d.inconsistencies.length;byId('proposals-add').hidden=!proposals.length;
  tell(proposals.length?proposals.length+' exigence(s) repérée(s). Décochez celles qui ne conviennent pas.':'Aucune exigence repérée dans ce document.')}
 catch(x){tell(x.message)}finally{go.disabled=false}};
byId('proposals').onsubmit=async e=>{
 e.preventDefault();const items=[...byId('proposal-list').querySelectorAll('input:checked')].map(x=>proposals[x.value]);if(!items.length){tell('Sélectionnez au moins une exigence.');return}
 try{const d=await api('/'+current.id+'/requirements',{method:'POST',body:JSON.stringify({items})});byId('proposals').hidden=true;byId('extract').reset();await loadMatrix();tell(d.added+' exigence(s) ajoutée(s).')}catch(x){tell(x.message)}};
byId('requirements-export').onclick=()=>{
 // Une cellule commençant par =, +, - ou @ serait exécutée par un tableur.
 const field=v=>{v=String(v);if(/^\s*[=+\-@]/.test(v))v="'"+v;return '"'+v.replaceAll('"','""')+'"'};
 const lines=[['Exigence','Catégorie','Obligatoire','Évaluation','Justification','Évaluée par','Évaluée le (UTC)','Page'],...matrix.map(x=>[x.label,categories[x.category],x.mandatory?'Oui':'Non',reviews[x.status],x.evidence,x.reviewer,x.reviewed_at,x.page??''])];
 const url=URL.createObjectURL(new Blob(['﻿'+lines.map(l=>l.map(field).join(';')).join('\r\n')],{type:'text/csv;charset=utf-8'})),a=make('a');a.href=url;a.download='matrice-conformite.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
