import {prepareArticleFormExport} from '../scripts/public-cms-new-article-export.mjs';
const form=document.querySelector('#article'),status=document.querySelector('#status'),languages=document.querySelector('#languages');
const fields={};
function node(tag,text){const e=document.createElement(tag);if(text)e.textContent=text;return e;}
function field(parent,label,max,multiline=false){const wrap=node('label',label),input=node(multiline?'textarea':'input');input.required=true;input.maxLength=max;wrap.append(input);parent.append(wrap);return input;}
for(const [lang,label] of [['fr','Français'],['en','English']]){
 const panel=node('fieldset');panel.lang=lang;panel.append(node('legend',label));languages.append(panel);
 const entry={title:field(panel,'Titre / Title',140),description:field(panel,'Description',320,true),sections:[]};fields[lang]=entry;
 const list=node('div');panel.append(list);const add=node('button','Ajouter une section / Add section');add.type='button';panel.append(add);
 function refresh(){add.disabled=entry.sections.length>=12;for(const s of entry.sections)s.remove.disabled=entry.sections.length===1;}
 function section(){if(entry.sections.length>=12)return;const group=node('fieldset');group.append(node('legend','Section'));const item={title:field(group,'Titre / Title',100),content:field(group,'Contenu / Content',800,true),remove:node('button','Supprimer / Remove')};item.remove.type='button';group.append(item.remove);list.append(group);entry.sections.push(item);item.remove.addEventListener('click',()=>{if(entry.sections.length<=1)return;entry.sections.splice(entry.sections.indexOf(item),1);group.remove();refresh();});refresh();}
 add.addEventListener('click',section);section();
}
form.addEventListener('submit',event=>{event.preventDefault();try{
 const input={slug:document.querySelector('#slug').value};for(const lang of ['fr','en']){const e=fields[lang];input[lang]={title:e.title.value,description:e.description.value,sections:e.sections.map(s=>({title:s.title.value,content:s.content.value}))};}
 const result=prepareArticleFormExport(input);const url=URL.createObjectURL(new Blob([result.json],{type:'application/json'}));try{const a=node('a');a.href=url;a.download=result.filename;a.click();}finally{setTimeout(()=>URL.revokeObjectURL(url),1000);}status.textContent='Brouillon exporté — aucune publication.';
 }catch{status.textContent='Brouillon invalide : vérifier les champs FR/EN, les longueurs et le texte brut.';}
});
