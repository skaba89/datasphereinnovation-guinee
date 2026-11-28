const $=id=>document.getElementById(id);let items=[],revision=0;
const kinds=['photo','sector','hero','illustration','logo'],rights=['owned','licensed','permission-granted','public-domain'];
function validate(value){
 if(!value||value.schema_version!==1||value.publication_authorized!==false||!Array.isArray(value.items)||value.items.length>2000)throw Error('Catalogue invalide');
 const seen=new Set();
 return value.items.map(x=>{
  if(!x||typeof x.id!=='string'||!/^[a-z0-9][a-z0-9-]{0,63}$/.test(x.id)||seen.has(x.id)||!kinds.includes(x.kind)||!rights.includes(x.rights)||x.status!=='DRAFT'||x.rights_review!=='PENDING'||x.publication_authorized!==false||typeof x.sha256!=='string'||!/^[a-f0-9]{64}$/.test(x.sha256))throw Error('Ressource invalide');
  for(const k of ['altFr','altEn'])if(typeof x[k]!=='string'||!x[k].trim()||x[k].length>250||/[\u0000-\u001f\u007f]/.test(x[k]))throw Error('Description invalide');
  if(typeof x.sourceUrl!=='string'||x.sourceUrl.length>2048)throw Error('Source invalide');
  const url=new URL(x.sourceUrl);if(url.protocol!=='https:'||url.username||url.password)throw Error('Source invalide');
  seen.add(x.id);return x;
 });
}
function render(){
 const query=$('search').value.trim().toLowerCase(),kind=$('kind').value;
 const matches=items.filter(x=>(!kind||x.kind===kind)&&[x.id,x.altFr,x.altEn].some(t=>t.toLowerCase().includes(query)));
 $('items').replaceChildren();$('status').textContent=matches.length+' / '+items.length+' ressources — brouillons non publiés';
 for(const x of matches){const card=document.createElement('article');for(const [tag,value] of [['h2',x.id],['small',x.kind+' · DRAFT'],['p',x.altFr],['p',x.altEn],['small','Droits déclarés : '+x.rights],['small','Revue des droits : en attente'],['small','Source : '+x.sourceUrl],['small','SHA-256 : '+x.sha256]]){const node=document.createElement(tag);node.textContent=value;card.append(node);} $('items').append(card);}
}
$('catalog').addEventListener('change',async()=>{const current=++revision,file=$('catalog').files[0];if(!file)return;try{if(file.size>4*1024*1024)throw Error('Catalogue trop volumineux');const next=validate(JSON.parse(await file.text()));if(current!==revision)return;items=next;render();}catch{if(current===revision)$('status').textContent='Import refusé. Catalogue précédent conservé.';}finally{if(current===revision)$('catalog').value='';}});
$('search').addEventListener('input',render);$('kind').addEventListener('change',render);
