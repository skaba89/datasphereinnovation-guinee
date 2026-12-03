import {defaultNavigationOrder,requireNavigationOrder} from '../scripts/public-navigation.mjs';
import {defaultSubmenuOrder,requireSubmenuOrder} from '../scripts/public-submenus.mjs';
import {defaultHomeOrder,requireHomeOrder} from '../scripts/public-home-layout.mjs';
import {getSpacingPreset,requireSpacing} from '../scripts/public-spacing.mjs';
import {defaultTypography,requireTypography} from '../scripts/public-typography.mjs';
import {palettes,defaultPalette,validateCustomPalette} from '../scripts/public-palettes.mjs';
const $=id=>document.getElementById(id),roles=['night','primary','accent','gold','surface'],kinds=['hero','sector','photo','illustration'];
let typography={...defaultTypography},spacing=null,homeOrder=[...defaultHomeOrder];
let navigationOrder=[...defaultNavigationOrder],submenuOrder=structuredClone(defaultSubmenuOrder);
const navLabels={expertises:['Expertises','Expertise'],offres:['Nos offres','Our services'],references:['Références','Experience'],carriere:['Carrières','Careers'],apropos:['À propos','About us'],solutions:['Solutions','Solutions'],secteurs:['Secteurs','Industries'],blog:['Blog','Blog'],consulting:['Conseil & performance','Consulting & performance'],technology:['Technologie & innovation','Technology & innovation'],projects:['Secteurs & projets','Industries & projects'],operations:['Transport, logistique et industries','Transport, logistics and industries'],business:['Entreprises, commerce et finance','Business, retail and finance'],institutions:['Institutions et services à la population','Institutions and public services']};
const homeLabels={offres:'Nos offres',services:'Nos expertises',technologies:'Nos technologies',references:'Références professionnelles',secteurs:'Secteurs d’activité',approche:'Notre approche',apropos:'À propos de DSIG',carriere:'Carrières'};
const spacingFields={};
const spacingLabels={sectionMobile:['Sections mobile',20,48],sectionDesktop:['Sections ordinateur',32,88],gap:['Entre les cartes',10,28],cardPadding:['Marges internes',12,28]};

let previewToken=null,previewBusy=false,editorial;
const designLimit=2*1024*1024;
let slots=[],items=[],assigned=new Map(),colors={...palettes[defaultPalette]},registryReady=false,catalogReady=false;
const revision={slots:0,catalog:0,config:0};
const names={origine:'DSIG Origine (bleu nuit et turquoise) — officiel',violet:'DSIG Violet Premium',corporate:'Corporate Premium',ocean:'Ocean',forest:'Forest',graphite:'Graphite'};
function option(value,label){const o=document.createElement('option');o.value=value;o.textContent=label;return o;}
for(const id of Object.keys(palettes))$('preset').append(option(id,names[id]??id));
$('preset').append(option('custom','Personnalisée'));
const fields={};
for(const role of roles){const wrap=document.createElement('div'),label=document.createElement('label'),input=document.createElement('input');label.htmlFor='color-'+role;label.textContent=role;input.id=label.htmlFor;input.type='color';input.addEventListener('input',()=>{colors[role]=input.value;$('preset').value='custom';update();});wrap.append(label,input);$('colors').append(wrap);fields[role]=input;}
const typeFields={};
for(const [key,value] of Object.entries(defaultTypography)){const wrap=document.createElement('div'),label=document.createElement('label'),input=document.createElement('input');label.htmlFor='type-'+key;label.textContent=key.replace('Mobile',' — mobile').replace('Desktop',' — ordinateur');input.id=label.htmlFor;input.type='number';input.step='1';input.min='16';input.max='44';input.value=value;input.addEventListener('input',()=>{typography[key]=input.valueAsNumber;update();});wrap.append(label,input);$('typography-fields').append(wrap);typeFields[key]=input;}
function loadTypography(value){typography={...value};for(const key of Object.keys(typeFields))typeFields[key].value=typography[key];}
$('typography-reset').addEventListener('click',()=>{loadTypography(defaultTypography);update();});
for(const [key,[name,min,max]] of Object.entries(spacingLabels)){
 const wrap=document.createElement('div'),label=document.createElement('label'),input=document.createElement('input');
 label.htmlFor='spacing-'+key;label.textContent=name+' (px)';input.id=label.htmlFor;input.type='number';input.min=min;input.max=max;input.step='1';
 input.addEventListener('input',()=>{if(spacing===null)return;spacing[key]=input.valueAsNumber;$('spacing-preset').value='custom';update();});
 wrap.append(label,input);$('spacing-fields').append(wrap);spacingFields[key]=input;
}
function loadSpacing(value){
 spacing=value===null?null:{...value};
 const selected=spacing===null?'original':['compact','comfortable'].find(id=>Object.keys(spacingLabels).every(k=>getSpacingPreset(id)[k]===spacing[k]))??'custom';
 $('spacing-preset').value=selected;
 for(const [key,input] of Object.entries(spacingFields)){input.disabled=spacing===null;input.value=spacing===null?'':spacing[key];}
}
$('spacing-preset').addEventListener('change',()=>{const id=$('spacing-preset').value;if(id==='custom'){if(spacing===null)loadSpacing(getSpacingPreset('compact'));$('spacing-preset').value='custom';}else loadSpacing(getSpacingPreset(id));update();});
$('spacing-reset').addEventListener('click',()=>{loadSpacing(null);update();});
loadSpacing(null);
function renderHomeOrder(focusId){
 const list=$('home-order');list.replaceChildren();
 homeOrder.forEach((id,index)=>{
  const row=document.createElement('li'),name=document.createElement('span');row.dataset.section=id;name.textContent=homeLabels[id];row.append(name);
  for(const [direction,delta,label] of [['up',-1,'Monter'],['down',1,'Descendre']]){
   const b=document.createElement('button');b.type='button';b.id='home-'+id+'-'+direction;b.textContent=label;b.setAttribute('aria-label',label+' '+homeLabels[id]);b.disabled=index+delta<0||index+delta>=homeOrder.length;
   b.addEventListener('click',()=>{const next=[...homeOrder];[next[index],next[index+delta]]=[next[index+delta],next[index]];homeOrder=[...requireHomeOrder(next)];renderHomeOrder(b.id);$('home-status').textContent=homeLabels[id]+' : position '+(index+delta+1)+' sur '+homeOrder.length;update();});
   row.append(b);
  }
  list.append(row);
 });
 if(focusId){const b=$(focusId);if(b&&!b.disabled)b.focus();else if(b)b.parentElement.querySelector('button:not(:disabled)')?.focus();}
}
$('home-reset').addEventListener('click',()=>{homeOrder=[...defaultHomeOrder];renderHomeOrder();$('home-status').textContent='Ordre officiel restauré.';update();});
renderHomeOrder();
function renderNavigation(focusId){
 const lang=$('nav-language').value==='en'?1:0;
 for(const [group,order] of [['navigation',navigationOrder],['expertises',submenuOrder.expertises],['secteurs',submenuOrder.secteurs]]){
  const list=$(group+'-order');list.replaceChildren();
  order.forEach((id,index)=>{
   const row=document.createElement('li'),name=document.createElement('span');row.dataset.entry=id;name.textContent=navLabels[id][lang];row.append(name);
   for(const [direction,delta,label] of [['up',-1,'Monter'],['down',1,'Descendre']]){
    const b=document.createElement('button');b.type='button';b.id=group+'-'+id+'-'+direction;b.textContent=label;b.setAttribute('aria-label',label+' '+name.textContent);b.disabled=index+delta<0||index+delta>=order.length;
    b.addEventListener('click',()=>{
     const next=[...order];[next[index],next[index+delta]]=[next[index+delta],next[index]];
     if(group==='navigation')navigationOrder=[...requireNavigationOrder(next)];
     else submenuOrder=structuredClone(requireSubmenuOrder({...submenuOrder,[group]:next}));
     renderNavigation(b.id);$('navigation-status').textContent=name.textContent+' : position '+(index+delta+1)+' sur '+order.length;update();
    });row.append(b);
   }
   list.append(row);
  });
 }
 if(focusId){const b=$(focusId);if(b&&!b.disabled)b.focus();else if(b)b.parentElement.querySelector('button:not(:disabled)')?.focus();}
}
$('nav-language').addEventListener('change',()=>renderNavigation());
$('navigation-reset').addEventListener('click',()=>{navigationOrder=[...defaultNavigationOrder];submenuOrder=structuredClone(defaultSubmenuOrder);renderNavigation();$('navigation-status').textContent='Navigation officielle restaurée.';update();});
renderNavigation();
function update(){let spacingValid=true;try{if(spacing!==null)requireSpacing(spacing);}catch{spacingValid=false;}
 $('spacing-status').textContent=!spacingValid?'Espacements invalides.':spacing===null?'Design original conservé.':'Espacements conformes.';
 if(spacingValid){const sample=$('spacing-sample');for(const k of Object.keys(spacingLabels))sample.style.removeProperty('--'+k);if(spacing!==null)for(const [k,v] of Object.entries(spacing))sample.style.setProperty('--'+k,v+'px');}
 let typeValid=true;try{requireTypography(typography);}catch{typeValid=false;}$('typography-status').textContent=typeValid?'Tailles conformes.':'Tailles ou hiérarchie invalides.';if(typeValid)for(const node of $('type-sample').querySelectorAll('[data-heading]')){const key=node.dataset.heading;node.style.fontSize='clamp('+typography[key+'Mobile']+'px,2.8vw,'+typography[key+'Desktop']+'px)';}const v=validateCustomPalette(colors);$('contrast').textContent=v.valid?'Contrastes vérifiés — revue visuelle nécessaire.':'Contrastes insuffisants.';for(const [role,value] of Object.entries(v.colors))$('sample').style.setProperty('--'+role,value);$('export').disabled=!(v.valid&&typeValid&&spacingValid&&registryReady&&catalogReady);$('config-import').disabled=!(registryReady&&catalogReady);$('preview').disabled=!previewToken||previewBusy||$('export').disabled;}
function load(id){colors={...palettes[id]};$('preset').value=id;for(const role of roles)fields[role].value=colors[role];update();}
$('preset').addEventListener('change',()=>{if(Object.hasOwn(palettes,$('preset').value))load($('preset').value);});
function validateSlots(v){if(!v||v.schema_version!==1||v.publication_authorized!==false||!Array.isArray(v.slots)||v.slots.length>200)throw Error('Registre invalide');const seen=new Set();return v.slots.map(x=>{if(!x||typeof x.slot!=='string'||! /^[a-z0-9-]{1,100}$/.test(x.slot)||seen.has(x.slot)||!kinds.includes(x.kind))throw Error('Emplacement invalide');seen.add(x.slot);return {slot:x.slot,kind:x.kind};});}
function validateCatalog(v){if(!v||v.schema_version!==1||v.publication_authorized!==false||!Array.isArray(v.items)||v.items.length>2000)throw Error('Catalogue invalide');const seen=new Set();return v.items.map(x=>{if(!x||typeof x.id!=='string'||! /^[a-z0-9][a-z0-9-]{0,63}$/.test(x.id)||seen.has(x.id)||![...kinds,'logo'].includes(x.kind)||x.status!=='DRAFT'||x.rights_review!=='PENDING'||x.publication_authorized!==false||typeof x.sha256!=='string'||! /^[a-f0-9]{64}$/.test(x.sha256)||typeof x.altFr!=='string'||!x.altFr.trim()||x.altFr.length>250)throw Error('Média invalide');seen.add(x.id);return {id:x.id,kind:x.kind,altFr:x.altFr,sha256:x.sha256};});}
function render(){const q=$('filter').value.toLowerCase();$('assignments').replaceChildren();for(const slot of slots.filter(s=>s.slot.includes(q))){const row=document.createElement('div'),label=document.createElement('label'),select=document.createElement('select');select.id='slot-'+slot.slot;label.htmlFor=select.id;label.textContent=slot.slot;select.append(option('','Visuel par défaut'));for(const item of items.filter(i=>i.kind===slot.kind))select.append(option(item.id,item.id+' — '+item.altFr));select.value=assigned.get(slot.slot)??'';select.addEventListener('change',()=>{if(select.value)assigned.set(slot.slot,select.value);else assigned.delete(slot.slot);});row.append(label,select);$('assignments').append(row);}update();}
for(const [id,validator] of [['slots',validateSlots],['catalog',validateCatalog]])$(id).addEventListener('change',async()=>{const current=++revision[id],file=$(id).files[0];if(!file)return;try{if(file.size>4*1024*1024)throw Error('Fichier trop volumineux');const result=validator(JSON.parse(await file.text()));if(current!==revision[id])return;if(id==='slots'){slots=result;registryReady=true;}else{items=result;catalogReady=true;}for(const [slot,media] of assigned){const s=slots.find(x=>x.slot===slot);if(!s||!items.some(x=>x.id===media&&x.kind===s.kind))assigned.delete(slot);}$('status').textContent=slots.length+' emplacements · '+items.length+' médias';render();}catch{if(current===revision[id])$('status').textContent='Import refusé — données précédentes conservées.';}finally{if(current===revision[id])$(id).value='';}});
$('filter').addEventListener('input',render);
$('editor').addEventListener('submit',e=>{e.preventDefault();const v=validateCustomPalette(colors);if($('export').disabled)return;const config=currentConfig();const url=URL.createObjectURL(new Blob([JSON.stringify(config,null,2)+'\n'],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='dsig-design-config.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
load(defaultPalette);

const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
async function digest(value){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(value)))),b=>b.toString(16).padStart(2,'0')).join('');}
async function readConfig(value){
 let nextEditorial;
 if(value?.schema_version===6||(value&&Object.hasOwn(value,'editorial'))){
  if(location.hostname!=='127.0.0.1'||!previewToken)throw Error('Local validation required');
  const response=await fetch('/api/design-validate',{method:'POST',headers:{'Content-Type':'application/json','X-DSIG-Preview-Token':previewToken},body:JSON.stringify(value)});
  if(!response.ok)throw Error('Invalid V6');
  value=await response.json();if(value.schema_version!==6||value.publication_authorized!==false)throw Error('Invalid V6 response');
  nextEditorial=value.editorial;
 }
 let nextColors,entries,saved=false,nextTypography=defaultTypography,nextSpacing=null,nextHomeOrder=defaultHomeOrder,nextNavigationOrder=defaultNavigationOrder,nextSubmenuOrder=defaultSubmenuOrder;
 if(value&&typeof value==='object'&&!Array.isArray(value)&&Object.hasOwn(value,'colors')&&Object.hasOwn(value,'assignments')&&Object.keys(value).every(k=>['colors','assignments','typography','spacing','homeOrder','navigationOrder','submenuOrder'].includes(k))){
  if(Object.hasOwn(value,'homeOrder'))nextHomeOrder=requireHomeOrder(value.homeOrder);
  if(Object.hasOwn(value,'navigationOrder'))nextNavigationOrder=requireNavigationOrder(value.navigationOrder);
  if(Object.hasOwn(value,'submenuOrder'))nextSubmenuOrder=requireSubmenuOrder(value.submenuOrder);
  if(Object.hasOwn(value,'spacing'))nextSpacing=value.spacing===null&&['homeOrder','navigationOrder','submenuOrder'].some(k=>Object.hasOwn(value,k))?null:requireSpacing(value.spacing);
  if(Object.hasOwn(value,'typography'))nextTypography=requireTypography(value.typography);
  nextColors=value.colors;entries=value.assignments;
 }else if([1,2,3,4,5,6].includes(value?.schema_version)&&exact(value,['schema_version','theme','media','id','status','publication_authorized',...(value.schema_version>=2?['typography']:[]),...(value.schema_version>=3?['spacing']:[]),...(value.schema_version>=4?['homeOrder']:[]),...(value.schema_version>=5?['navigationOrder','submenuOrder']:[]),...(value.schema_version===6?['editorial']:[])])&&value.status==='DRAFT'&&value.publication_authorized===false){
  saved=true;
  let theme=null;
  if(value.theme!==null){
   const t=value.theme;
   if(!exact(t,['schema_version','colors','id','status','publication_authorized'])||t.schema_version!==1||t.status!=='DRAFT'||t.publication_authorized!==false)throw Error('Invalid theme');
   const v=validateCustomPalette(t.colors);
   const payload={schema_version:1,colors:v.colors};
   if(!v.valid||t.id!==await digest(payload))throw Error('Theme integrity mismatch');
   theme={...payload,id:t.id,status:'DRAFT',publication_authorized:false};
  }
  nextColors=theme?.colors??null;entries=value.media;
  if(!Array.isArray(entries))throw Error('Invalid media');
  const media=entries.map(m=>{if(!exact(m,['slot','mediaId','source_sha256']))throw Error('Invalid media');return {slot:m.slot,mediaId:m.mediaId,source_sha256:m.source_sha256};});
  const payload={schema_version:value.schema_version,theme,media};if(value.schema_version>=2){nextTypography=requireTypography(value.typography);payload.typography=nextTypography;}
  if(value.schema_version>=3){nextSpacing=value.schema_version>=4&&value.spacing===null?null:requireSpacing(value.spacing);payload.spacing=nextSpacing;}
  if(value.schema_version>=4){nextHomeOrder=requireHomeOrder(value.homeOrder);payload.homeOrder=nextHomeOrder;}
  if(value.schema_version>=5){nextNavigationOrder=requireNavigationOrder(value.navigationOrder);nextSubmenuOrder=requireSubmenuOrder(value.submenuOrder);payload.navigationOrder=nextNavigationOrder;payload.submenuOrder=nextSubmenuOrder;}
  if(value.schema_version===6)payload.editorial=nextEditorial;
  if(value.id!==await digest(payload))throw Error('Design integrity mismatch');
 }
 else throw Error('Invalid configuration');
 const v=validateCustomPalette(nextColors===null?palettes[defaultPalette]:nextColors);
 if(!v.valid||!Array.isArray(entries)||entries.length>slots.length)throw Error('Invalid configuration');
 const next=new Map();
 for(const e of entries){
  if(!exact(e,saved?['slot','mediaId','source_sha256']:['slot','mediaId'])||typeof e.slot!=='string'||typeof e.mediaId!=='string'||next.has(e.slot))throw Error('Invalid assignment');
  const slot=slots.find(s=>s.slot===e.slot),item=items.find(i=>i.id===e.mediaId);
  if(!slot||!item||slot.kind!==item.kind||(saved&&item.sha256!==e.source_sha256))throw Error('Incompatible media');
  next.set(e.slot,e.mediaId);
 }
 return {editorial:nextEditorial,colors:v.colors,assigned:next,typography:nextTypography,spacing:nextSpacing,homeOrder:nextHomeOrder,navigationOrder:nextNavigationOrder,submenuOrder:nextSubmenuOrder};
}
$('config-import').addEventListener('change',async()=>{
 const current=++revision.config,slotRevision=revision.slots,catalogRevision=revision.catalog,file=$('config-import').files[0];
 if(!file)return;
 try{
  if(!registryReady||!catalogReady||file.size>designLimit)throw Error('Invalid import');
  const next=await readConfig(JSON.parse(await file.text()));
  if(current!==revision.config)return;
  if(slotRevision!==revision.slots||catalogRevision!==revision.catalog)throw Error('Inventory changed during import');
  editorial=next.editorial;colors={...next.colors};assigned=next.assigned;loadTypography(next.typography);loadSpacing(next.spacing);homeOrder=[...next.homeOrder];renderHomeOrder();$('home-status').textContent='Ordre importé.';navigationOrder=[...next.navigationOrder];submenuOrder=structuredClone(next.submenuOrder);renderNavigation();$('navigation-status').textContent='Navigation importée.';
  $('preset').value=Object.keys(palettes).find(id=>roles.every(r=>palettes[id][r]===colors[r]))??'custom';
  for(const role of roles)fields[role].value=colors[role];
  render();$('config-status').textContent='Configuration rouverte — brouillon non publié.';
 }catch{if(current===revision.config)$('config-status').textContent='Import refusé — configuration précédente conservée.';}
 finally{if(current===revision.config)$('config-import').value='';}
});

function currentConfig(){return {...(editorial===undefined?{}:{editorial}),navigationOrder:requireNavigationOrder(navigationOrder),submenuOrder:requireSubmenuOrder(submenuOrder),homeOrder:requireHomeOrder(homeOrder),...(spacing===null?{}:{spacing:requireSpacing(spacing)}),typography:requireTypography(typography),colors:validateCustomPalette(colors).colors,assignments:[...assigned].sort(([a],[b])=>a.localeCompare(b)).map(([slot,mediaId])=>({slot,mediaId}))};}
if(location.hostname==='127.0.0.1'){
 fetch('/api/preview-session',{cache:'no-store'}).then(async r=>{if(!r.ok)return;const v=await r.json();if(typeof v.token==='string'&&/^[a-f0-9]{64}$/.test(v.token)){previewToken=v.token;$('preview-status').textContent='Service local connecté.';update();}}).catch(()=>{});
}
$('preview').addEventListener('click',async()=>{
 if($('preview').disabled)return;
 previewBusy=true;update();$('preview-link').hidden=true;$('preview-status').textContent='Génération en cours…';
 try{
  const response=await fetch('/api/preview',{method:'POST',headers:{'Content-Type':'application/json','X-DSIG-Preview-Token':previewToken},body:JSON.stringify(currentConfig())});
  if(!response.ok)throw Error('Preview rejected');
  const result=await response.json();
  if(result.publication_authorized!==false||result.url!=='/')throw Error('Invalid response');
  $('preview-link').href='/';$('preview-link').hidden=false;$('preview-status').textContent='Prévisualisation générée — brouillon non publié.';
 }catch{$('preview-status').textContent='Prévisualisation refusée. Vérifier les médias et les couleurs.';}
 finally{previewBusy=false;update();}
});

 // Private editing of existing hero and SEO overrides; server validates before committing.
 const panel=document.createElement('section');
 const heading=document.createElement('h2');heading.textContent='Contenus et référencement V6';panel.append(heading);
 const description=document.createElement('p');description.textContent='Modifier les surcharges de la bannière, du SEO, de la vision et de la direction. Les autres moteurs restent inchangés.';panel.append(description);
 const editors={};
 for(const [key,label] of [['heroContent','Bannière FR/EN'],['seoEditorial','SEO par route'],['institutionContent','Vision et institution FR/EN'],['leadershipContent','Direction FR/EN'],['homeEditorial','Sections accueil FR/EN'],['offerEditorial','Offres FR/EN'],['expertiseEditorial','Expertises FR/EN'],['sectorEditorial','Secteurs FR/EN'],['solutionEditorial','Solutions FR/EN'],['blogEditorial','Articles FR/EN']]){
  const l=document.createElement('label'),t=document.createElement('textarea');t.id='v6-'+key;l.htmlFor=t.id;l.textContent=label;t.rows=8;t.spellcheck=false;panel.append(l,t);editors[key]=t;
 }
 const refreshButton=document.createElement('button');refreshButton.type='button';refreshButton.textContent='Charger les surcharges actuelles';
 const applyButton=document.createElement('button');applyButton.type='button';applyButton.textContent='Valider les modifications';
 const editorialStatus=document.createElement('p');editorialStatus.setAttribute('role','status');panel.append(refreshButton,applyButton,editorialStatus);
 $('editor').insertBefore(panel,$('export'));
 let snapshot;
 function refreshEditorial(){snapshot=JSON.stringify(currentConfig());for(const [k,t] of Object.entries(editors))t.value=editorial&&Object.hasOwn(editorial,k)?JSON.stringify(editorial[k],null,2):'';editorialStatus.textContent='Surcharges chargées. Vide = contenu par défaut.';}
 refreshButton.addEventListener('click',refreshEditorial);
 refreshEditorial();
 applyButton.addEventListener('click',async()=>{
  if(applyButton.disabled)return;
  applyButton.disabled=true;
  try{
   if(!previewToken||$('export').disabled||snapshot!==JSON.stringify(currentConfig()))throw Error('Refresh required');
   const config=currentConfig(),next=structuredClone(editorial??{});
   for(const [k,t] of Object.entries(editors)){if(t.value.trim())next[k]=JSON.parse(t.value);else delete next[k];}
   const body=JSON.stringify({...config,editorial:next});
   if(new TextEncoder().encode(body).length>designLimit)throw Error('Too large');
   const response=await fetch('/api/design-validate',{method:'POST',headers:{'Content-Type':'application/json','X-DSIG-Preview-Token':previewToken},body});
   if(!response.ok)throw Error('Rejected');
   const result=await response.json();
   if(result.schema_version!==6||result.publication_authorized!==false||snapshot!==JSON.stringify(currentConfig()))throw Error('Configuration changed');
   editorial=result.editorial;refreshEditorial();editorialStatus.textContent='Modifications validées — brouillon non publié.';
  }catch{editorialStatus.textContent='Modification refusée. Recharger les surcharges et vérifier les champs JSON.';}
  finally{applyButton.disabled=false;}
 });

 // Field-oriented editing of a complete bilingual hero override. The JSON panel remains available.
 const heroFields=document.createElement('fieldset'),heroLegend=document.createElement('legend');
 heroLegend.textContent='Bannière — formulaire FR/EN';heroFields.append(heroLegend);
 const heroInputs={fr:{},en:{}};
 for(const lang of ['fr','en']){
  const h=document.createElement('h3');h.textContent=lang==='fr'?'Français':'English';heroFields.append(h);
  for(const [key,label,max] of [['eyebrow','Surtitre',100],['heading','Titre',90],['emphasis','Accent du titre',90],['description','Description',320],['note','Note',160],['action','Libellé du bouton',45]]){
   const input=document.createElement(key==='description'?'textarea':'input'),l=document.createElement('label');
   input.id='hero-field-'+lang+'-'+key;input.maxLength=max;l.htmlFor=input.id;l.textContent=label+' ('+lang.toUpperCase()+')';
   heroFields.append(l,input);heroInputs[lang][key]=input;
  }
 }
 const heroLoad=document.createElement('button'),heroCopy=document.createElement('button'),heroMessage=document.createElement('p');
 heroLoad.type=heroCopy.type='button';heroLoad.textContent='Charger le JSON de la bannière';heroCopy.textContent='Transférer vers le brouillon JSON';heroMessage.setAttribute('role','status');
 heroFields.append(heroLoad,heroCopy,heroMessage);panel.insertBefore(heroFields,editors.heroContent.previousElementSibling);
 heroLoad.addEventListener('click',()=>{
  try{
   const value=JSON.parse(editors.heroContent.value);
   for(const lang of ['fr','en'])for(const key of Object.keys(heroInputs[lang]))if(typeof value?.[lang]?.[key]!=='string')throw Error('Incomplete hero');
   for(const lang of ['fr','en'])for(const [key,input] of Object.entries(heroInputs[lang]))input.value=value[lang][key];
   heroMessage.textContent='Champs chargés.';
  }catch{heroMessage.textContent='Aucune surcharge complète à charger. Saisir les deux langues.';}
 });
 heroCopy.addEventListener('click',()=>{
  const value=Object.fromEntries(['fr','en'].map(lang=>[lang,Object.fromEntries(Object.entries(heroInputs[lang]).map(([key,input])=>[key,input.value.trim()]))]));
  if(Object.values(value).some(v=>Object.values(v).some(s=>!s))){heroMessage.textContent='Tous les champs FR et EN sont obligatoires.';return;}
  editors.heroContent.value=JSON.stringify(value,null,2);
  heroMessage.textContent='JSON préparé. Utiliser Valider les modifications pour appliquer le brouillon.';
 });

 // Route-specific SEO editor; writes only to the existing editable JSON until validated.
 const seoBox=document.createElement('fieldset'),seoLegend=document.createElement('legend');
 seoLegend.textContent='Référencement — formulaire par page';seoBox.append(seoLegend);
 const routeLabel=document.createElement('label'),routeSelect=document.createElement('select');
 routeSelect.id='seo-route';routeLabel.htmlFor=routeSelect.id;routeLabel.textContent='Page publique';seoBox.append(routeLabel,routeSelect);
 const seoInputs={};
 for(const [key,label,max] of [['title','Titre SEO',140],['description','Description SEO',320],['shareTitle','Titre de partage',140],['shareDescription','Description de partage',320]]){
  const l=document.createElement('label'),input=document.createElement('textarea');input.id='seo-field-'+key;l.htmlFor=input.id;l.textContent=label;input.maxLength=max;input.rows=2;seoBox.append(l,input);seoInputs[key]=input;
 }
 const seoLoad=document.createElement('button'),seoCopy=document.createElement('button'),seoMessage=document.createElement('p');
 seoLoad.type=seoCopy.type='button';seoLoad.textContent='Charger cette page';seoCopy.textContent='Transférer les champs SEO';seoCopy.disabled=seoLoad.disabled=true;seoMessage.setAttribute('role','status');seoBox.append(seoLoad,seoCopy,seoMessage);panel.insertBefore(seoBox,editors.seoEditorial.previousElementSibling);
 let loadedRoute=null,loadedSeo=null;
 const seoObject=()=>{const value=JSON.parse(editors.seoEditorial.value.trim()||'{}');if(!value||typeof value!=='object'||Array.isArray(value))throw Error('Invalid SEO');return value;};
 function loadSeo(){try{const value=seoObject(),route=routeSelect.value;if(!route)throw Error('Missing route');for(const [k,input] of Object.entries(seoInputs))input.value=value[route]?.[k]??'';loadedRoute=route;loadedSeo=editors.seoEditorial.value;seoMessage.textContent='Page chargée. Vide = aucune surcharge.';}catch{loadedRoute=null;seoMessage.textContent='JSON SEO invalide.';}}
 seoLoad.addEventListener('click',loadSeo);
 routeSelect.addEventListener('change',()=>{loadedRoute=null;for(const input of Object.values(seoInputs))input.value='';seoMessage.textContent='Charger la page sélectionnée avant modification.';});
 seoCopy.addEventListener('click',()=>{try{
  if(!loadedRoute||loadedRoute!==routeSelect.value||loadedSeo!==editors.seoEditorial.value)throw Error('Reload required');
  const value=seoObject(),fields=Object.fromEntries(Object.entries(seoInputs).map(([k,input])=>[k,input.value.trim()]).filter(([,v])=>v));
  if(Object.keys(fields).length)value[loadedRoute]=fields;else delete value[loadedRoute];
  editors.seoEditorial.value=JSON.stringify(value,null,2);loadedSeo=editors.seoEditorial.value;seoMessage.textContent='JSON préparé. Valider les modifications pour appliquer.';
 }catch{seoMessage.textContent='Recharger la page avant de transférer les champs.';}});
 if(location.hostname==='127.0.0.1')fetch('/api/editorial-routes',{cache:'no-store'}).then(async r=>{if(!r.ok)throw Error('Routes');const data=await r.json();if(data.publication_authorized!==false||!Array.isArray(data.routes)||data.routes.some(x=>typeof x!=='string'))throw Error('Routes');for(const route of data.routes)routeSelect.append(option(route,route));seoLoad.disabled=seoCopy.disabled=false;}).catch(()=>{seoMessage.textContent='Catalogue des pages indisponible.';});

 // Form fields reuse the existing transactional JSON validation.
 for(const [engine,label,fields] of [
  ['institutionContent','Vision et engagements',[['tag','Surtitre',80],['title','Titre',120],['missionTitle','Titre mission',60],['mission','Mission',280],['ambitionTitle','Titre ambition',60],['ambition','Ambition',280],['commitmentsTitle','Titre engagements',60],['commitments','Engagements',280]]],
  ['leadershipContent','Direction',[['tag','Surtitre',80],['title','Titre',120],['moussaBio','Biographie Moussa',400],['sekounaBio','Biographie Sekouna',400]]]
 ]){
  const fieldset=document.createElement('fieldset'),legend=document.createElement('legend');legend.textContent=label+' — FR/EN';fieldset.append(legend);
  const inputs={fr:{},en:{}};
  for(const lang of ['fr','en'])for(const [key,name,max] of fields){
   const input=document.createElement(max>120?'textarea':'input'),l=document.createElement('label');input.id=engine+'-'+lang+'-'+key;l.htmlFor=input.id;l.textContent=name+' ('+lang.toUpperCase()+')';input.maxLength=max;fieldset.append(l,input);inputs[lang][key]=input;
  }
  const load=document.createElement('button'),copy=document.createElement('button'),status=document.createElement('p');load.type=copy.type='button';load.textContent='Charger '+label;copy.textContent='Transférer '+label;status.setAttribute('role','status');fieldset.append(load,copy,status);
  panel.insertBefore(fieldset,editors[engine].previousElementSibling);
  let baseline=null;
  load.addEventListener('click',()=>{try{
   const raw=editors[engine].value,value=raw.trim()?JSON.parse(raw):null;
   for(const lang of ['fr','en'])for(const [key,input] of Object.entries(inputs[lang]))input.value=value?.[lang]?.[key]??'';
   baseline=raw;status.textContent='Champs chargés. Les biographies sont facultatives dans les deux langues.';
  }catch{baseline=null;status.textContent='JSON invalide.';}});
  copy.addEventListener('click',()=>{
   if(baseline===null||baseline!==editors[engine].value){status.textContent='Recharger les champs avant transfert.';return;}
   const value=Object.fromEntries(['fr','en'].map(lang=>[lang,Object.fromEntries(Object.entries(inputs[lang]).map(([k,input])=>[k,input.value.trim()]))]));
   if(Object.values(value).some(v=>Object.entries(v).some(([k,s])=>!k.endsWith('Bio')&&!s))){status.textContent='Compléter les champs obligatoires.';return;}
   editors[engine].value=JSON.stringify(value,null,2);baseline=editors[engine].value;status.textContent='JSON préparé. Valider les modifications pour appliquer.';
  });
 }

 // Edit one bilingual homepage section without replacing other overrides.
 const homeBox=document.createElement('fieldset'),homeLegend=document.createElement('legend');
 homeLegend.textContent='Sections éditoriales de l’accueil';homeBox.append(homeLegend);
 const homeChoice=document.createElement('select'),homeChoiceLabel=document.createElement('label');
 homeChoice.id='home-editorial-choice';homeChoiceLabel.htmlFor=homeChoice.id;homeChoiceLabel.textContent='Section et langue';homeBox.append(homeChoiceLabel,homeChoice);
 for(const lang of ['fr','en'])for(const section of ['offres','services','secteurs','approche','carriere'])homeChoice.append(option(lang+':'+section,lang.toUpperCase()+' — '+section));
 const homeCopyFields={};
 for(const [key,label,max] of [['tag','Surtitre',80],['title','Titre',120],['description','Description',280]]){
  const l=document.createElement('label'),input=document.createElement('textarea');input.id='home-editorial-'+key;l.htmlFor=input.id;l.textContent=label;input.maxLength=max;homeBox.append(l,input);homeCopyFields[key]=input;
 }
 const homeLoad=document.createElement('button'),homeTransfer=document.createElement('button'),homeMessage=document.createElement('p');
 homeLoad.type=homeTransfer.type='button';homeLoad.textContent='Charger la section';homeTransfer.textContent='Transférer la section';homeMessage.setAttribute('role','status');homeBox.append(homeLoad,homeTransfer,homeMessage);panel.insertBefore(homeBox,editors.homeEditorial.previousElementSibling);
 let homeBaseline=null,homeSelected=null;
 const homeObject=()=>{const v=JSON.parse(editors.homeEditorial.value.trim()||'{"fr":{},"en":{}}');if(!v||typeof v!=='object'||Array.isArray(v)||!v.fr||!v.en||typeof v.fr!=='object'||typeof v.en!=='object'||Array.isArray(v.fr)||Array.isArray(v.en))throw Error('Invalid home overrides');return v;};
 homeChoice.addEventListener('change',()=>{homeSelected=null;for(const input of Object.values(homeCopyFields))input.value='';homeMessage.textContent='Charger la section sélectionnée.';});
 homeLoad.addEventListener('click',()=>{try{const [lang,section]=homeChoice.value.split(':'),v=homeObject();for(const [key,input] of Object.entries(homeCopyFields))input.value=v[lang][section]?.[key]??'';homeBaseline=editors.homeEditorial.value;homeSelected=homeChoice.value;homeMessage.textContent='Section chargée. Trois champs vides retirent la surcharge.';}catch{homeSelected=null;homeMessage.textContent='JSON invalide.';}});
 homeTransfer.addEventListener('click',()=>{try{
  if(homeSelected!==homeChoice.value||homeBaseline!==editors.homeEditorial.value)throw Error('Reload');
  const [lang,section]=homeSelected.split(':'),v=homeObject(),fields=Object.fromEntries(Object.entries(homeCopyFields).map(([k,input])=>[k,input.value.trim()]));
  if(Object.values(fields).every(s=>!s))delete v[lang][section];
  else{if(Object.values(fields).some(s=>!s))throw Error('Incomplete');v[lang][section]=fields;}
  editors.homeEditorial.value=JSON.stringify(v,null,2);homeBaseline=editors.homeEditorial.value;homeMessage.textContent='Section préparée. Valider les modifications pour appliquer.';
 }catch{homeMessage.textContent='Recharger la section et compléter les trois champs ou les vider tous.';}});

 // Canonical routes supply selectable existing slugs; no new public routes are created.
 for(const [engine,label,prefix,fields] of [
  ['offerEditorial','Offres','/offres-',[['description','Description',320],['deliverables','Livrables',400],['examples.0','Exemple 1',150],['examples.1','Exemple 2',150],['examples.2','Exemple 3',150]]],
  ['expertiseEditorial','Expertises','/expertise-',[['description','Description',320],['benefit','Bénéfice',400],['scope','Périmètre',500],['deliverables','Livrables',500]]]
 ]){
  const box=document.createElement('fieldset'),legend=document.createElement('legend');legend.textContent=label+' — FR/EN';box.append(legend);
  const select=document.createElement('select'),l=document.createElement('label');select.id=engine+'-choice';l.htmlFor=select.id;l.textContent='Contenu et langue';box.append(l,select);
  const inputs={};
  for(const [key,name,max] of fields){const input=document.createElement('textarea'),labelNode=document.createElement('label');input.id=engine+'-'+key.replace('.','-');labelNode.htmlFor=input.id;labelNode.textContent=name;input.maxLength=max;box.append(labelNode,input);inputs[key]=input;}
  const load=document.createElement('button'),transfer=document.createElement('button'),status=document.createElement('p');load.type=transfer.type='button';load.textContent='Charger '+label;transfer.textContent='Transférer '+label;load.disabled=transfer.disabled=true;status.setAttribute('role','status');box.append(load,transfer,status);panel.insertBefore(box,editors[engine].previousElementSibling);
  let baseline=null,selected=null;
  const get=()=>{const v=JSON.parse(editors[engine].value.trim()||'{"fr":{},"en":{}}');if(!v||!v.fr||!v.en||typeof v.fr!=='object'||typeof v.en!=='object'||Array.isArray(v.fr)||Array.isArray(v.en))throw Error('Invalid content');return v;};
  select.addEventListener('change',()=>{selected=null;for(const input of Object.values(inputs))input.value='';});
  load.addEventListener('click',()=>{try{const [lang,slug]=select.value.split(':'),entry=get()[lang][slug];for(const [key,input] of Object.entries(inputs))input.value=key.startsWith('examples.')?entry?.examples?.[Number(key.slice(-1))]??'':entry?.[key]??'';baseline=editors[engine].value;selected=select.value;status.textContent='Contenu chargé.';}catch{selected=null;status.textContent='JSON invalide.';}});
  transfer.addEventListener('click',()=>{try{if(!selected||selected!==select.value||baseline!==editors[engine].value)throw Error('Reload');const [lang,slug]=selected.split(':'),v=get(),values=Object.fromEntries(Object.entries(inputs).map(([k,input])=>[k,input.value.trim()]));if(Object.values(values).every(x=>!x))delete v[lang][slug];else{if(Object.values(values).some(x=>!x))throw Error('Incomplete');v[lang][slug]=engine==='offerEditorial'?{description:values.description,deliverables:values.deliverables,examples:[values['examples.0'],values['examples.1'],values['examples.2']]}:values;}editors[engine].value=JSON.stringify(v,null,2);baseline=editors[engine].value;status.textContent='Brouillon préparé. Valider les modifications.';}catch{status.textContent='Recharger et compléter tous les champs ou les vider tous.';}});
  if(location.hostname==='127.0.0.1')fetch('/api/editorial-routes',{cache:'no-store'}).then(async response=>{if(!response.ok)throw Error('Routes');const data=await response.json();if(data.publication_authorized!==false||!Array.isArray(data.routes))throw Error('Routes');for(const route of data.routes.filter(x=>typeof x==='string'&&x.startsWith(prefix)&&x.endsWith('.html')&&!x.startsWith('/expertise-en-'))){const slug=route.slice(prefix.length,-5);if(!/^[a-z0-9-]+$/.test(slug))continue;for(const lang of ['fr','en'])select.append(option(lang+':'+slug,lang.toUpperCase()+' — '+slug));}load.disabled=transfer.disabled=!select.options.length;}).catch(()=>{status.textContent='Catalogue indisponible.';});
 }

 // Sector and solution catalogues are supplied by the local canonical contract.
 for(const [engine,label,fields] of [
 ['sectorEditorial','Secteurs',[['description','Description',320],...Array.from({length:5},(_,i)=>[['sections.'+i+'.0','Titre '+(i+1),100],['sections.'+i+'.1','Texte '+(i+1),500]]).flat()]],
 ['solutionEditorial','Solutions',[['audience','Public cible',160],['benefit','Bénéfices',280]]]
 ]){
 const box=document.createElement('fieldset'),legend=document.createElement('legend');legend.textContent=label+' — FR/EN';box.append(legend);
 const choice=document.createElement('select'),l=document.createElement('label');choice.id=engine+'-choice';l.htmlFor=choice.id;l.textContent='Contenu et langue';box.append(l,choice);
 const inputs={};
 for(const [key,name,max] of fields){const input=document.createElement('textarea'),labelNode=document.createElement('label');input.id=engine+'-'+key.replaceAll('.','-');labelNode.htmlFor=input.id;labelNode.textContent=name;input.maxLength=max;box.append(labelNode,input);inputs[key]=input;}
 const load=document.createElement('button'),transfer=document.createElement('button'),status=document.createElement('p');load.type=transfer.type='button';load.textContent='Charger '+label;transfer.textContent='Transférer '+label;load.disabled=transfer.disabled=true;status.setAttribute('role','status');box.append(load,transfer,status);panel.insertBefore(box,editors[engine].previousElementSibling);
 let baseline=null,selected=null;
 const get=()=>{const v=JSON.parse(editors[engine].value.trim()||'{"fr":{},"en":{}}');if(!v||!v.fr||!v.en||typeof v.fr!=='object'||typeof v.en!=='object'||Array.isArray(v.fr)||Array.isArray(v.en))throw Error('Invalid content');return v;};
 choice.addEventListener('change',()=>{selected=null;for(const input of Object.values(inputs))input.value='';});
 load.addEventListener('click',()=>{try{const [lang,slug]=choice.value.split(':'),entry=get()[lang][slug];for(const [key,input] of Object.entries(inputs))input.value=key.split('.').reduce((v,k)=>v?.[k],entry)??'';baseline=editors[engine].value;selected=choice.value;status.textContent='Contenu chargé.';}catch{selected=null;status.textContent='JSON invalide.';}});
 transfer.addEventListener('click',()=>{try{
 if(!selected||selected!==choice.value||baseline!==editors[engine].value)throw Error('Reload');const [lang,slug]=selected.split(':'),v=get(),values=Object.fromEntries(Object.entries(inputs).map(([k,input])=>[k,input.value.trim()]));
 if(Object.values(values).every(x=>!x))delete v[lang][slug];else{if(Object.values(values).some(x=>!x))throw Error('Incomplete');v[lang][slug]=engine==='sectorEditorial'?{description:values.description,sections:Array.from({length:5},(_,i)=>[values['sections.'+i+'.0'],values['sections.'+i+'.1']])}:values;}
 editors[engine].value=JSON.stringify(v,null,2);baseline=editors[engine].value;status.textContent='Brouillon préparé. Valider les modifications.';
 }catch{status.textContent='Recharger et compléter tous les champs ou les vider tous.';}});
 if(location.hostname==='127.0.0.1')fetch('/api/editorial-catalogues',{cache:'no-store'}).then(async response=>{if(!response.ok)throw Error('Catalogue');const data=await response.json();if(data.publication_authorized!==false||!Array.isArray(data[engine]))throw Error('Catalogue');for(const slug of data[engine]){if(typeof slug!=='string'||!/^[a-z0-9-]+$/.test(slug))throw Error('Slug');for(const lang of ['fr','en'])choice.append(option(lang+':'+slug,lang.toUpperCase()+' — '+slug));}load.disabled=transfer.disabled=!choice.options.length;}).catch(()=>{status.textContent='Catalogue indisponible.';});
 }

 // Existing articles only; section counts come from the canonical catalogue.
 const blogBox=document.createElement('fieldset'),blogLegend=document.createElement('legend');blogLegend.textContent='Articles du blog — FR/EN';blogBox.append(blogLegend);
 const blogChoice=document.createElement('select'),blogLabel=document.createElement('label');blogChoice.id='blog-editorial-choice';blogLabel.htmlFor=blogChoice.id;blogLabel.textContent='Article et langue';blogBox.append(blogLabel,blogChoice);
 const blogFields=document.createElement('div');blogBox.append(blogFields);
 const blogLoad=document.createElement('button'),blogTransfer=document.createElement('button'),blogStatus=document.createElement('p');blogLoad.type=blogTransfer.type='button';blogLoad.textContent='Charger article';blogTransfer.textContent='Transférer article';blogLoad.disabled=blogTransfer.disabled=true;blogStatus.setAttribute('role','status');blogBox.append(blogLoad,blogTransfer,blogStatus);panel.insertBefore(blogBox,editors.blogEditorial.previousElementSibling);
 const blogCatalogue=new Map();let blogInputs={},blogBaseline=null,blogSelected=null;
 function resetBlog(){blogSelected=null;blogInputs={};blogFields.replaceChildren();blogTransfer.disabled=true;}
 const blogObject=()=>{const v=JSON.parse(editors.blogEditorial.value.trim()||'{"fr":{},"en":{}}');if(!v||!v.fr||!v.en||typeof v.fr!=='object'||typeof v.en!=='object'||Array.isArray(v.fr)||Array.isArray(v.en))throw Error('Invalid blog');return v;};
 blogChoice.addEventListener('change',resetBlog);
 blogLoad.addEventListener('click',()=>{resetBlog();try{
 const choice=blogChoice.value,meta=blogCatalogue.get(choice);if(!meta)throw Error('Unknown article');const [lang,slug]=choice.split(':'),entry=blogObject()[lang][slug];
 for(const [key,name,max] of [['title','Titre',140],['description','Description',320],...Array.from({length:meta},(_,i)=>[['sections.'+i+'.0','Titre section '+(i+1),100],['sections.'+i+'.1','Texte section '+(i+1),800]]).flat()]){
 const l=document.createElement('label'),input=document.createElement('textarea');input.id='blog-editorial-'+key.replaceAll('.','-');l.htmlFor=input.id;l.textContent=name;input.maxLength=max;input.value=key.split('.').reduce((v,k)=>v?.[k],entry)??'';blogFields.append(l,input);blogInputs[key]=input;
 }
 blogSelected=choice;blogBaseline=editors.blogEditorial.value;blogTransfer.disabled=false;blogStatus.textContent='Article chargé.';
 }catch{resetBlog();blogStatus.textContent='JSON ou catalogue invalide.';}});
 blogTransfer.addEventListener('click',()=>{try{
 if(!blogSelected||blogSelected!==blogChoice.value||blogBaseline!==editors.blogEditorial.value)throw Error('Reload');
 const [lang,slug]=blogSelected.split(':'),v=blogObject(),values=Object.fromEntries(Object.entries(blogInputs).map(([k,input])=>[k,input.value.trim()]));
 if(Object.values(values).every(x=>!x))delete v[lang][slug];else{if(Object.values(values).some(x=>!x))throw Error('Incomplete');v[lang][slug]={title:values.title,description:values.description,sections:Array.from({length:blogCatalogue.get(blogSelected)},(_,i)=>[values['sections.'+i+'.0'],values['sections.'+i+'.1']])};}
 editors.blogEditorial.value=JSON.stringify(v,null,2);blogBaseline=editors.blogEditorial.value;blogStatus.textContent='Brouillon préparé. Valider les modifications.';
 }catch{blogStatus.textContent='Recharger et compléter tous les champs ou les vider tous.';}});
 if(location.hostname==='127.0.0.1')fetch('/api/editorial-catalogues',{cache:'no-store'}).then(async response=>{if(!response.ok)throw Error('Catalogue');const data=await response.json();if(data.publication_authorized!==false||!Array.isArray(data.blogEditorial))throw Error('Catalogue');for(const item of data.blogEditorial){if(typeof item.slug!=='string'||!/^[a-z0-9-]+$/.test(item.slug))throw Error('Slug');for(const lang of ['fr','en']){const count=item[lang];if(!Number.isSafeInteger(count)||count<1||count>100)throw Error('Section count');const value=lang+':'+item.slug;blogCatalogue.set(value,count);blogChoice.append(option(value,lang.toUpperCase()+' — '+item.slug));}}blogLoad.disabled=!blogChoice.options.length;}).catch(()=>{blogStatus.textContent='Catalogue indisponible.';});

 // Local dashboard reflects the active draft, not production analytics.
 const dashboard=document.createElement('section');dashboard.id='studio-dashboard';
 const dashboardTitle=document.createElement('h2');dashboardTitle.textContent='Tableau de bord de l’atelier';dashboard.append(dashboardTitle);
 const dashboardGrid=document.createElement('div');dashboardGrid.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,140px),1fr));gap:12px';dashboard.append(dashboardGrid);
 const metrics={};
 for(const [key,label] of [['routes','Pages configurables'],['engines','Moteurs éditoriaux'],['overrides','Moteurs personnalisés'],['slots','Emplacements importés'],['media','Médias importés'],['assigned','Médias affectés']]){
 const card=document.createElement('div'),value=document.createElement('strong'),caption=document.createElement('p');card.style.cssText='border:1px solid #ded4eb;border-radius:8px;padding:12px;min-width:0';value.id='dashboard-'+key;value.style.fontSize='24px';caption.textContent=label;card.append(value,caption);dashboardGrid.append(card);metrics[key]=value;
 }
 const dashboardStatus=document.createElement('p');dashboardStatus.setAttribute('role','status');dashboard.append(dashboardStatus);
 $('editor').before(dashboard);
 let routeCount=null;
 function renderDashboard(){
 const values={routes:routeCount??'—',engines:Object.keys(editors).length,overrides:Object.keys(editorial??{}).length,slots:registryReady?slots.length:'—',media:catalogReady?items.length:'—',assigned:assigned.size};
 for(const [key,value] of Object.entries(values)){const next=String(value);if(metrics[key].textContent!==next)metrics[key].textContent=next;}
 const status=registryReady&&catalogReady?'Inventaires chargés — brouillon non publié.':'Importer les inventaires pour commencer.';
 if(dashboardStatus.textContent!==status)dashboardStatus.textContent=status;
 }
 renderDashboard();
 const dashboardObserver=new MutationObserver(renderDashboard);
 for(const id of ['status','config-status','assignments'])dashboardObserver.observe($(id),{childList:true,subtree:true,characterData:true});
 dashboardObserver.observe(editorialStatus,{childList:true,subtree:true,characterData:true});
 if(location.hostname==='127.0.0.1')fetch('/api/editorial-routes',{cache:'no-store'}).then(async response=>{if(!response.ok)throw Error('Routes');const data=await response.json();if(data.publication_authorized!==false||!Array.isArray(data.routes)||data.routes.some(r=>typeof r!=='string'))throw Error('Routes');routeCount=data.routes.length;renderDashboard();}).catch(()=>{});
