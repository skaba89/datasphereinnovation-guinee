// Team support page. Every rule is enforced by the server; this page only shows what it allows.
const $=id=>document.getElementById(id);
let token='',epoch=0,page=1,timer,opened='',organizationEpoch=0,organizationTimer;
const STATES={OUVERT:'Ouvert',EN_COURS:'En cours',ATTENTE_CLIENT:'Attente client',RESOLU:'Résolu'};
const PRIORITIES={CRITIQUE:'Critique',HAUTE:'Haute',NORMALE:'Normale',BASSE:'Basse'};
const CATEGORIES={INCIDENT:'Incident',ACCES:'Accès',QUESTION:'Question',EVOLUTION:'Évolution',FACTURATION:'Facturation',AUTRE:'Autre'};
const ACTIONS={OUVERT:'Ouverture',ETAT:'État',AFFECTATION:'Affectation',CATEGORIE:'Catégorie',PRIORITE:'Priorité',RESOLU:'Résolution',ROUVERT:'Réouverture',EVALUE:'Avis du client'};
const el=(tag,text='',cls='')=>{const n=document.createElement(tag);if(cls)n.className=cls;n.textContent=text;return n};
const notice=text=>{$('notice').textContent=text};
const fill=(select,choices,value)=>{select.replaceChildren(...Object.entries(choices).map(([v,l])=>{const o=el('option',l);o.value=v;return o}));if(value!==undefined)select.value=value};
async function api(path,method='GET',body){
 const r=await fetch('/api/admin/crm/'+path,{method,headers:{Authorization:'Bearer '+token,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});
 const d=await r.json();if(!r.ok)throw Error(d.error);return d;
}
function field(form,label,name,tag='textarea',max=4000,required=true){
 const wrap=el('label',label,tag==='textarea'?'wide':''),input=el(tag);
 input.name=name;input.required=required;if(tag!=='select')input.maxLength=max;
 wrap.append(input);form.append(wrap);return input;
}
function thread(title,items,describe){
 const list=el('ul','','thread');
 for(const x of items){const [cls,who,text]=describe(x),li=el('li','',cls);li.append(el('small',who+' · '+x.created_at));if(text)li.append(el('p',text));list.append(li)}
 return [el('h4',title),items.length?list:el('p','Aucun élément.','muted')];
}
// Text being typed survives a refresh, including after a refusal caused by a newer version.
const drafts=box=>Object.fromEntries([...box.querySelectorAll('textarea')].map(x=>[x.name,x.value]));

async function openTicket(id,box,keep={},focus=true){
 const t=token,d=await api('customer-success/'+id);if(!token||token!==t||opened!==id||!box.isConnected)return;
 const x=d.ticket,portal=x.request_text!==null,resolved=x.status==='RESOLU';
 box.replaceChildren();
 box.append(...(portal?thread('Échanges avec le client',d.messages,m=>[m.side==='EQUIPE'?'team':'',m.side==='EQUIPE'?'Équipe ('+m.author+')':'Client ('+m.author+')',m.body]):[]));
 const act=(form,path,method,payload)=>{form.onsubmit=async e=>{
  e.preventDefault();const b=form.querySelector('button'),saved=drafts(box);b.disabled=true;let done=false;
  try{await api('customer-success/'+id+path,method,payload());done=true}catch(error){notice(error.message);b.disabled=false}
  if(!token||token!==t)return;
  if(done){for(const input of form.querySelectorAll('textarea'))delete saved[input.name];notice('Ticket mis à jour.');await load(saved).catch(error=>notice(error.message))}
  else{const message=$('notice').textContent;await openTicket(id,box,saved,false).catch(()=>{});notice(message)}
 }};
 const form=title=>{const f=el('form','','support-form');f.setAttribute('aria-label',title);return f};
 const send=(f,label)=>{f.append(el('button',label));box.append(f)};
 if(d.can_write&&portal&&!resolved){
  const f=form('Répondre au client'),body=field(f,'Réponse visible par le client','reply'),wrap=el('label','','check'),wait=el('input');
  wait.type='checkbox';wrap.append(wait,document.createTextNode('Attendre une réponse du client'));f.append(wrap);send(f,'Envoyer la réponse');
  act(f,'/messages','POST',()=>({version:x.version,body:body.value,wait:wait.checked}));
 }
 box.append(...thread('Notes internes (jamais visibles par le client)',d.notes,n=>['note',n.author,n.body]));
 if(d.can_write){
  const f=form('Ajouter une note interne'),body=field(f,'Nouvelle note interne','note');send(f,'Ajouter la note');
  act(f,'/notes','POST',()=>({body:body.value}));
 }
 if(d.can_write&&!resolved){
  const f=form('Suivi du ticket'),status=field(f,'État du ticket','status','select'),who=field(f,'Affecté à','assignee_id','select',0,false),category=field(f,'Catégorie','category','select'),priority=field(f,'Priorité','priority','select');
  fill(status,Object.fromEntries([x.status,...d.moves].map(s=>[s,STATES[s]])),x.status);
  const people=[['','Personne'],...d.assignees.map(a=>[a.id,a.username])];
  who.replaceChildren(...people.map(([v,l])=>{const o=el('option',l);o.value=v;return o}));who.value=x.assignee_active?x.assignee_id:'';
  fill(category,CATEGORIES,x.category);fill(priority,PRIORITIES,x.priority);send(f,'Enregistrer le suivi');
  act(f,'','PATCH',()=>({version:x.version,category:category.value,priority:priority.value,assignee_id:who.value,...(status.value===x.status?{}:{status:status.value})}));
  const r=form('Résoudre le ticket'),note=field(r,portal?'Résolution du ticket (note interne)':'Résolution du ticket','resolution','textarea',1000);
  const reply=portal?field(r,'Dernier message visible par le client (facultatif)','client_reply','textarea',1000,false):null;
  let csat,nps,feedback;
  if(!portal){
   [csat,nps]=[['CSAT reçu (1 à 5)','csat',1,5],['NPS reçu (0 à 10)','nps',0,10]].map(([label,name,min,max])=>{const i=field(r,label,name,'input',2,false);i.type='number';i.min=min;i.max=max;return i});
   feedback=field(r,'Retour du client','feedback','textarea',1000,false);
  }
  send(r,'Résoudre le ticket client');const score=i=>!i||i.value===''?null:Number(i.value);
  act(r,'/resolve','POST',()=>({version:x.version,resolution:note.value,csat:score(csat),nps:score(nps),feedback_note:feedback?feedback.value:'',...(reply&&reply.value.trim()?{client_reply:reply.value}:{})}));
 }
 if(resolved){
  box.append(el('h4','Résolution'),el('p',x.closed_on+' · échéance '+(x.sla_met?'respectée':'dépassée')+' · '+x.resolution+(x.feedback_note?' · '+x.feedback_note:'')));
  if(d.can_write){const f=form('Rouvrir le ticket'),reason=field(f,'Motif de réouverture (interne)','reason','textarea',1000);send(f,'Rouvrir le ticket');act(f,'/reopen','POST',()=>({version:x.version,reason:reason.value}))}
 }
 if(d.ratings.length)box.append(...thread('Avis du client',d.ratings,r=>['',r.csat+' sur 5',r.comment]));
 const more=el('details');more.append(el('summary','Historique ('+d.history.length+')'),...thread('Historique',d.history,h=>['',(h.side==='CLIENT'?'Client':'Équipe')+(h.actor?' ('+h.actor+')':'')+' · '+(ACTIONS[h.action]||h.action),h.detail]).slice(1));box.append(more);
 for(const input of box.querySelectorAll('textarea'))if(keep[input.name])input.value=keep[input.name];
 if(focus)box.focus();
}

async function load(keep){
 const id=++epoch,t=token,d=await api('customer-success?'+new URLSearchParams({page,q:$('search').value,status:$('status').value,mine:$('mine').value}));
 if(!token||token!==t||id!==epoch)return;
 if(page>1&&!d.items.length){page--;return load(keep)}
 $('new-ticket').hidden=!d.can_write;
 $('delays').textContent='Sans date convenue, échéance en jours calendaires : '+Object.entries(d.delays).map(([p,n])=>PRIORITIES[p].toLowerCase()+' '+n).join(', ')+'.';
 const rows=[];let current=null;
 for(const x of d.items){
  const box=el('article','','ticket'+(x.overdue?' late':'')),button=el('button'),detail=el('div');
  detail.tabIndex=-1;detail.id='detail-'+x.id;detail.hidden=opened!==x.id;button.type='button';button.setAttribute('aria-controls',detail.id);
  const label=()=>{const open=!detail.hidden;button.textContent=open?'Fermer':'Ouvrir';button.setAttribute('aria-expanded',String(open));button.setAttribute('aria-label',(open?'Fermer':'Ouvrir')+' le ticket '+x.title)};label();
  box.append(el('h3',x.company+' · '+x.title),el('p',STATES[x.status]+' · priorité '+PRIORITIES[x.priority].toLowerCase()+' · '+CATEGORIES[x.category]+' · '+(x.assignee?x.assignee+(x.assignee_active?'':' (compte désactivé)'):'non affecté')),
   el('p',(x.status==='RESOLU'?'Résolu le '+x.closed_on:'Échéance '+x.due_on+(x.due_source==='CONVENUE'?' (convenue)':''))+(x.overdue?' · EN RETARD':''),x.overdue?'late-text':''));
  if(x.awaiting_team)box.append(el('p','Message du client sans réponse','late-text'));
  box.append(button,detail);rows.push(box);
  button.onclick=async()=>{
   if(!detail.hidden){opened='';detail.hidden=true;detail.replaceChildren();return label()}
   for(const other of document.querySelectorAll('#rows article>button[aria-expanded=true]'))other.click();
   opened=x.id;detail.hidden=false;label();try{await openTicket(x.id,detail)}catch(error){notice(error.message)}
  };
  if(opened===x.id)current=detail;
 }
 if(!rows.length)rows.push(el('p','Aucun ticket pour ces critères.','muted'));
 $('rows').replaceChildren(...rows);if(!current)opened='';
 $('account-rows').replaceChildren(...d.accounts.map(a=>el('p',a.company+' : '+a.open+' ouvert(s), '+a.overdue+' retard(s), délai tenu '+a.sla_met+'/'+a.resolved+' · CSAT '+(a.csat_pct??'—')+' % (n='+a.csat_count+') · NPS '+(a.nps_score??'—')+' (n='+a.nps_count+') · '+(a.risk?'À surveiller':'Aucun signal détecté'))));
 $('pages').textContent='Page '+d.page+' · '+d.total+' ticket(s)';$('prev').disabled=d.page===1;$('next').disabled=d.page*d.page_size>=d.total;
 if(current)await openTicket(opened,current,keep);
}
const refresh=()=>{if(token)load().catch(error=>notice(error.message))};
async function organizations(){
 const t=token,id=++organizationEpoch,d=await api('organizations?'+new URLSearchParams({q:$('org-search').value}));if(!token||token!==t||id!==organizationEpoch)return;
 const clients=d.items.filter(x=>x.kind==='CLIENT'),select=$('ticket-form').elements.organization_id;
 select.replaceChildren(...[['','Sélectionner'],...clients.map(x=>[x.id,x.name])].map(([v,l])=>{const o=el('option',l);o.value=v;return o}));
}
$('new-ticket').ontoggle=()=>{if($('new-ticket').open)organizations().catch(error=>notice(error.message))};
$('org-search').oninput=()=>{clearTimeout(organizationTimer);organizationTimer=setTimeout(()=>{if(token)organizations().catch(error=>notice(error.message))},300)};
fill($('ticket-form').elements.category,CATEGORIES,'AUTRE');fill($('ticket-form').elements.priority,PRIORITIES,'NORMALE');
$('ticket-form').onsubmit=async e=>{
 e.preventDefault();const f=e.target,b=e.submitter,v=Object.fromEntries(new FormData(f));if(!v.due_on)delete v.due_on;b.disabled=true;
 try{await api('customer-success','POST',v);f.elements.title.value=f.elements.due_on.value='';notice('Ticket ouvert.');page=1;await load()}catch(error){notice(error.message)}finally{b.disabled=false}
};
$('login-form').onsubmit=async e=>{e.preventDefault();token=$('token').value;$('token').value='';page=1;try{await load();$('login').hidden=true;$('workspace').hidden=false;notice('Connecté.')}catch(error){token='';notice(error.message)}};
for(const id of ['status','mine'])$(id).onchange=()=>{page=1;refresh()};
$('search').oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>{page=1;refresh()},250)};
$('prev').onclick=()=>{page--;refresh()};$('next').onclick=()=>{page++;refresh()};
$('logout').onclick=()=>{epoch++;organizationEpoch++;clearTimeout(timer);clearTimeout(organizationTimer);token=opened='';page=1;for(const id of ['rows','account-rows'])$(id).replaceChildren();$('ticket-form').reset();$('ticket-form').elements.organization_id.replaceChildren();$('new-ticket').open=false;$('search').value='';$('workspace').hidden=true;$('login').hidden=false;notice('Déconnecté.')};
