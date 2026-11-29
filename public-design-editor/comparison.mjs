const $=id=>document.getElementById(id);
let report=null,busy=false;
const engineLabels={heroContent:'Bannière',homeEditorial:'Accueil',institutionContent:'Institution',leadershipContent:'Direction',offerEditorial:'Offres',expertiseEditorial:'Expertises',sectorEditorial:'Secteurs',solutionEditorial:'Solutions',blogEditorial:'Blog',seoEditorial:'SEO'};
const labels={added:'Ajout',modified:'Modification',removed:'Suppression'};
function render(){
 const out=$('compare-results');out.replaceChildren();
 if(!report)return;
 const filter=$('compare-filter').value;
 const selected=report.changes.filter(c=>filter==='all'||c.kind===filter);
 if(!selected.length){const p=document.createElement('p');p.textContent='Aucun changement pour ce filtre.';out.append(p);return;}
 const groups=new Map();
 for(const change of selected){if(!groups.has(change.engine))groups.set(change.engine,[]);groups.get(change.engine).push(change);}
 for(const [engine,changes] of groups){
 const section=document.createElement('section'),title=document.createElement('h3');
 title.textContent=(engineLabels[engine]??engine)+' — '+changes.length+' changement(s)';section.append(title);
 for(const change of changes){
  const article=document.createElement('article'),heading=document.createElement('h3');
  heading.textContent=labels[change.kind]+' — '+change.path;article.append(heading);
  for(const [key,label] of [['before','Avant'],['after','Après']]){
   const p=document.createElement('p');
   p.textContent=label+' : '+(Object.hasOwn(change,key)?JSON.stringify(change[key]):'Aucune surcharge');article.append(p);
  }
  section.append(article);
 }
 out.append(section);
 }
}
$('compare-filter').addEventListener('change',render);
for(const id of ['compare-before','compare-after'])$(id).addEventListener('change',()=>{report=null;render();$('compare-status').textContent='Sélection modifiée.';});
$('compare-run').addEventListener('click',async()=>{
 if(busy)return;
 const files=['compare-before','compare-after'].map(id=>$(id).files[0]);
 report=null;render();busy=true;$('compare-run').disabled=true;
 for(const id of ['compare-before','compare-after'])$(id).disabled=true;
 try{
  if(location.hostname!=='127.0.0.1'||files.some(f=>!f||f.size>2*1024*1024))throw Error('Invalid files');
  const [before,after]=await Promise.all(files.map(async f=>JSON.parse(await f.text())));
  const session=await fetch('/api/preview-session',{cache:'no-store'});
  if(!session.ok)throw Error('Session');
  const {token}=await session.json();
  const response=await fetch('/api/editorial-comparison',{method:'POST',headers:{'Content-Type':'application/json','X-DSIG-Preview-Token':token},body:JSON.stringify({before,after})});
  if(!response.ok)throw Error('Rejected');
  const result=await response.json();
  if(result.publication_authorized!==false||result.scope!=='editorial_overrides'||!Array.isArray(result.changes))throw Error('Invalid response');
  report=result;$('compare-status').textContent=result.counts.added+' ajout(s) · '+result.counts.modified+' modification(s) · '+result.counts.removed+' suppression(s)';render();
 }catch{$('compare-status').textContent='Comparaison refusée. Vérifier les deux brouillons V6 et le service local.';}
 finally{busy=false;$('compare-run').disabled=false;for(const id of ['compare-before','compare-after'])$(id).disabled=false;}
});
