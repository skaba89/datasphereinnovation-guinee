const $=id=>document.getElementById(id);let items=[],revision=0;
const kinds=['photo','sector','hero','illustration','logo'],rights=['owned','licensed','permission-granted','public-domain'];
async function validate(value){
 if(!value||value.schema_version!==1||value.publication_authorized!==false||!Array.isArray(value.items)||value.items.length>2000)throw Error('Catalogue invalide');
 const seen=new Set();
 return Promise.all(value.items.map(async x=>{
  if(!x||typeof x.id!=='string'||!/^[a-z0-9][a-z0-9-]{0,63}$/.test(x.id)||seen.has(x.id)||!kinds.includes(x.kind)||!rights.includes(x.rights)||x.status!=='DRAFT'||x.rights_review!=='PENDING'||x.publication_authorized!==false||typeof x.sha256!=='string'||!/^[a-f0-9]{64}$/.test(x.sha256))throw Error('Ressource invalide');
  for(const k of ['altFr','altEn'])if(typeof x[k]!=='string'||!x[k].trim()||x[k].length>250||/[\u0000-\u001f\u007f]/.test(x[k]))throw Error('Description invalide');
  if(typeof x.sourceUrl!=='string'||x.sourceUrl.length>2048)throw Error('Source invalide');
  const url=new URL(x.sourceUrl);if(url.protocol!=='https:'||url.username||url.password)throw Error('Source invalide');
  seen.add(x.id);
  if(x.thumbnail!==undefined){
   const t=x.thumbnail;
   if(!t||typeof t.base64!=="string"||t.base64.length>27308||!Number.isInteger(t.width)||t.width<1||t.width>320||!Number.isInteger(t.height)||t.height<1||t.height>240||! /^[a-f0-9]{64}$/.test(t.sha256))throw Error("Miniature invalide");
   const bytes=Uint8Array.from(atob(t.base64),c=>c.charCodeAt(0));
   if(bytes.length>20480||String.fromCharCode(...bytes.slice(0,4))!=="RIFF"||String.fromCharCode(...bytes.slice(8,12))!=="WEBP")throw Error("Format miniature invalide");
   const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
   if(digest!==t.sha256)throw Error("Empreinte miniature invalide");
  }
  return x;
 }));
}
function render(){
 const query=$('search').value.trim().toLowerCase(),kind=$('kind').value;
 const matches=items.filter(x=>(!kind||x.kind===kind)&&[x.id,x.altFr,x.altEn].some(t=>t.toLowerCase().includes(query)));
 $('items').replaceChildren();$('status').textContent=matches.length+' / '+items.length+' ressources — brouillons non publiés';
 for(const x of matches){const card=document.createElement('article');if(x.thumbnail){const img=document.createElement('img');img.src='data:image/webp;base64,'+x.thumbnail.base64;img.alt=x.altFr;img.width=x.thumbnail.width;img.height=x.thumbnail.height;img.loading='lazy';card.append(img);}for(const [tag,value] of [['h2',x.id],['small',x.kind+' · DRAFT'],['p',x.altFr],['p',x.altEn],['small','Droits déclarés : '+x.rights],['small','Revue des droits : en attente'],['small','Source : '+x.sourceUrl],['small','SHA-256 : '+x.sha256]]){const node=document.createElement(tag);node.textContent=value;card.append(node);} $('items').append(card);}
}
$('catalog').addEventListener('change',async()=>{const current=++revision,file=$('catalog').files[0];if(!file)return;try{if(file.size>4*1024*1024)throw Error('Catalogue trop volumineux');const next=await validate(JSON.parse(await file.text()));if(current!==revision)return;items=next;render();}catch{if(current===revision)$('status').textContent='Import refusé. Catalogue précédent conservé.';}finally{if(current===revision)$('catalog').value='';}});
$('search').addEventListener('input',render);$('kind').addEventListener('change',render);
