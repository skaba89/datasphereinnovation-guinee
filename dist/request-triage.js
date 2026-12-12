// Suggestion de tri IA : lecture, décision humaine, préremplissage. Rien n'est enregistré dans le suivi sans l'utilisateur.
function triageEditor(container,item,form){
 const path='/api/admin/requests/'+encodeURIComponent(item.id)+'/triage';
 const panel=document.createElement('details'),summary=document.createElement('summary'),body=document.createElement('div');
 summary.textContent='Aide au tri par IA';body.setAttribute('aria-live','polite');panel.append(summary,body);container.append(panel);
 const line=text=>{const p=document.createElement('p');p.textContent=text;body.append(p)};
 const button=(label,run)=>{const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=async()=>{b.disabled=true;try{await run()}catch(e){notice(e.message);b.disabled=false}};body.append(b)};
 const ask=label=>button(label,async()=>{await api(path,{method:'POST',body:'{}'});await refreshTriage()});
 const decide=(s,decision)=>api(path,{method:'PATCH',body:JSON.stringify({id:s.id,decision})});
 async function refreshTriage(){
  if(!token||!panel.isConnected||!panel.open)return;
  const d=await api(path),s=d.suggestion;if(!panel.isConnected)return;
  body.replaceChildren();
  if(!s){line('Le message est transmis sans nom ni coordonnées connues à l’assistant IA. La suggestion doit être vérifiée.');ask('Demander une suggestion');return}
  if(s.state==='EN_COURS'){line('Analyse en cours. Cela peut prendre une minute.');setTimeout(()=>refreshTriage().catch(e=>notice(e.message)),5000);return}
  if(s.state==='ECHEC'){line(s.message);ask('Réessayer');return}
  line('Suggestion générée par IA, à vérifier.');line('Catégorie : '+s.category);
  line('Priorité : '+(s.priority||(s.priority_withheld?'non proposée, car le message du client parle d’urgence':'non proposée')));line('Résumé : '+s.summary);
  if(s.state!=='PRETE'){line((s.state==='VALIDEE'?'Validée':'Rejetée')+' par '+s.decided_by+' le '+s.decided_at+' UTC.');ask('Nouvelle suggestion');return}
  button('Valider et préremplir le suivi',async()=>{await decide(s,'VALIDEE');if(s.priority)form.priority.value=s.priority;form.note.value=s.summary;form.panel.open=true;await refreshTriage();form.note.focus();notice('Suivi prérempli. Vérifiez puis enregistrez.')});
  button('Rejeter',async()=>{await decide(s,'REJETEE');await refreshTriage()});
 }
 panel.ontoggle=()=>{if(panel.open)refreshTriage().catch(e=>notice(e.message))};
}
