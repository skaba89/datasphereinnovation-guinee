const form=document.querySelector('#editor'),fileInput=document.querySelector('#file'),button=document.querySelector('#export'),status=document.querySelector('#status'),info=document.querySelector('#file-info'),checksum=document.querySelector('#checksum');
const get=id=>document.getElementById(id).value;
let selected=null,revision=0;
function refresh(){button.disabled=!selected||!form.checkValidity();}
fileInput.addEventListener('change',async()=>{
 const current=++revision;selected=null;checksum.textContent='';info.textContent='Aucune image sélectionnée.';status.textContent='';refresh();
 const file=fileInput.files[0];if(!file)return;
 try{
  if(file.size<24||file.size>2*1024*1024)throw Error('Taille non conforme');
  const buffer=await file.arrayBuffer(),bytes=new Uint8Array(buffer);
  const png=[137,80,78,71,13,10,26,10].every((v,i)=>bytes[i]===v)&&String.fromCharCode(...bytes.slice(12,16))==='IHDR';
  const webp=String.fromCharCode(...bytes.slice(0,4))==='RIFF'&&String.fromCharCode(...bytes.slice(8,12))==='WEBP';
  if(!png&&!webp)throw Error('Signature PNG ou WebP requise');
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',buffer)),b=>b.toString(16).padStart(2,'0')).join('');
  if(current!==revision)return;
  selected={sha256:digest};info.textContent=file.name+' — '+file.size+' octets — '+(png?'PNG':'WebP');checksum.textContent='SHA-256 : '+digest;status.textContent='Signature contrôlée. Décodage et revue des droits encore requis.';
 }catch(error){if(current===revision)status.textContent='Fichier refusé : '+error.message;}
 if(current===revision)refresh();
});
form.addEventListener('input',refresh);
form.addEventListener('submit',event=>{
 event.preventDefault();if(!selected||!form.reportValidity())return;
 try{
  const sourceUrl=get('sourceUrl'),url=new URL(sourceUrl);
  if(url.protocol!=='https:'||url.username||url.password||sourceUrl.length>2048)throw Error('Source HTTPS sans identifiants requise');
  const record={id:get('id'),kind:get('kind'),sourceUrl,rights:get('rights'),altFr:get('altFr'),altEn:get('altEn'),sha256:selected.sha256};
  for(const key of ['altFr','altEn'])if(!record[key].trim()||/[\u0000-\u001f\u007f]/.test(record[key]))throw Error('Texte alternatif invalide');
  const link=document.createElement('a'),urlBlob=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)+'\n'],{type:'application/json'}));
  link.href=urlBlob;link.download=record.id+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(urlBlob),1000);
  status.textContent='Métadonnées exportées. Importer avec le moteur local; aucune publication.';
 }catch(error){status.textContent=error.message;}
});
refresh();
