import {palettes,defaultPalette,validateCustomPalette} from '../scripts/public-palettes.mjs';
const labels={night:'Fond principal',primary:'Couleur secondaire',accent:'Boutons et accents',gold:'Accent doré',surface:'Fond des sections'};
const names={origine:'DSIG Origine (bleu nuit et turquoise) — officiel',violet:'DSIG Violet Premium',corporate:'Corporate Premium',ocean:'Ocean Business',forest:'Forest Executive',graphite:'Graphite Consulting'};
const preset=document.querySelector('#preset'),fields=document.querySelector('#fields'),sample=document.querySelector('#sample'),checks=document.querySelector('#checks'),status=document.querySelector('#status'),exportButton=document.querySelector('#export');
let colors={...palettes[defaultPalette]};
for(const [id,name] of Object.entries(names)){const option=document.createElement('option');option.value=id;option.textContent=name;preset.append(option);}
const custom=document.createElement('option');custom.value='custom';custom.textContent='Personnalisée';preset.append(custom);
const controls={};
for(const [key,label] of Object.entries(labels)){
 const l=document.createElement('label');l.htmlFor='hex-'+key;l.textContent=label;
 const row=document.createElement('div');row.className='field';
 const color=document.createElement('input');color.type='color';color.setAttribute('aria-label',label+' — sélecteur');
 const hex=document.createElement('input');hex.type='text';hex.id='hex-'+key;hex.maxLength=7;hex.pattern='#[0-9a-fA-F]{6}';hex.required=true;
 controls[key]={hex,color};
 for(const input of [color,hex])input.addEventListener('input',()=>{colors[key]=input.value;preset.value='custom';if(input===color)hex.value=color.value;else if(/^#[0-9a-f]{6}$/i.test(hex.value))color.value=hex.value;render();});
 row.append(color,hex);fields.append(l,row);
}
function render(){
 checks.replaceChildren();exportButton.disabled=true;
 try{
  const result=validateCustomPalette(colors);
  for(const [key,value] of Object.entries(result.colors))sample.style.setProperty('--'+key,value);
  for(const check of result.checks){const li=document.createElement('li');li.textContent=check.pair+' : '+check.ratio.toFixed(2)+' / '+check.minimum+' — '+(check.pass?'OK':'À corriger');checks.append(li);}
  status.textContent=result.valid?'Contrastes contrôlés conformes. Revue visuelle requise.':'Corriger les contrastes avant export.';
  exportButton.disabled=!result.valid;
 }catch{status.textContent='Utiliser cinq codes HEX valides.';}
}
function load(id){colors={...palettes[id]};preset.value=id;for(const [key,c] of Object.entries(controls)){c.hex.value=colors[key];c.color.value=colors[key];}render();}
preset.addEventListener('change',()=>{if(Object.hasOwn(palettes,preset.value))load(preset.value);});
document.querySelector('#reset').addEventListener('click',()=>load(defaultPalette));
document.querySelector('#editor').addEventListener('submit',event=>{event.preventDefault();const result=validateCustomPalette(colors);if(!result.valid)return;const url=URL.createObjectURL(new Blob([JSON.stringify(result.colors,null,2)+'\n'],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='dsig-palette-draft.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
load(defaultPalette);

const importInput=document.querySelector('#import-draft'),importStatus=document.querySelector('#import-status');
importInput.addEventListener('change',async()=>{
 const file=importInput.files[0];if(!file)return;
 try{
  if(file.size>4096)throw Error('Fichier trop volumineux');
  const result=validateCustomPalette(JSON.parse(await file.text()));
  if(!result.valid)throw Error('Contrastes insuffisants');
  colors={...result.colors};preset.value='custom';
  for(const [key,c] of Object.entries(controls)){c.hex.value=colors[key];c.color.value=colors[key];}
  render();importStatus.textContent='Brouillon importé. Aucun changement publié.';
 }catch{importStatus.textContent='Import refusé : fichier ou contrastes invalides.';}
 finally{importInput.value='';}
});
