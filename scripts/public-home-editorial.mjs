// Limited bilingual copy overrides for existing homepage introductions.
// Institutional/legal copy, references, contact and links remain protected.
export const homeEditorialSections=Object.freeze(['offres','services','secteurs','approche','carriere']);
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function requireHomeEditorial(input){
 if(!exact(input,['fr','en']))throw Error('Expected bilingual homepage editorial copy');
 return Object.freeze(Object.fromEntries(['fr','en'].map(lang=>{
  const v=input[lang];
  if(!v||typeof v!=='object'||Array.isArray(v)||Object.keys(v).some(k=>!homeEditorialSections.includes(k)))throw Error('Invalid editorial section');
  return [lang,Object.freeze(Object.fromEntries(homeEditorialSections.filter(k=>Object.hasOwn(v,k)).map(id=>{
   const copy=v[id];
   if(!exact(copy,['tag','title','description']))throw Error('Invalid editorial fields: '+id);
   const fields=Object.fromEntries(Object.entries({tag:80,title:120,description:280}).map(([key,max])=>{
    const text=copy[key];
    if(typeof text!=='string'||!text.trim()||text!==text.trim()||Array.from(text).length>max||/[\p{Cc}\p{Cf}<>]/u.test(text))throw Error('Invalid editorial text: '+lang+'.'+id+'.'+key);
    return [key,text];
   }));
   return [id,Object.freeze(fields)];
  })))];
 })));
}
const esc=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
export function applyHomeEditorial(html,input,lang){
 const content=requireHomeEditorial(input);
 if(!['fr','en'].includes(lang))throw Error('Invalid editorial language');
 for(const [id,copy] of Object.entries(content[lang])){
  const marker=new RegExp('(<section\\b[^>]*\\bid="'+id+'"[^>]*>)([\\s\\S]*?)(</section>)','g');
  const matches=[...html.matchAll(marker)];
  if(matches.length!==1)throw Error('Missing editorial section: '+id);
  const [whole,open,body,close]=matches[0];
  const head=/^<div class="section-head"><div><div class="tag">[^<]*<\/div><h2>(?:[^<]|<br>)*<\/h2><\/div><p>[^<]*<\/p><\/div>/;
  if(!head.test(body))throw Error('Unexpected editorial heading structure: '+id);
  const next=body.replace(head,()=>'<div class="section-head"><div><div class="tag">'+esc(copy.tag)+'</div><h2>'+esc(copy.title)+'</h2></div><p>'+esc(copy.description)+'</p></div>');
  html=html.replace(whole,()=>open+next+close);
 }
 return html;
}
