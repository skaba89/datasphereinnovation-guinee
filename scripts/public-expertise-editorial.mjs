// Validated bilingual expertise copy, independent of identity and routing.
const limits=Object.freeze({description:320,benefit:400,scope:500,deliverables:500});
export function requireExpertiseEditorial(input,slugs){
 const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
 if(!exact(input,['fr','en'])||!Array.isArray(slugs)||new Set(slugs).size!==slugs.length)throw Error('Invalid expertise editorial contract');
 return Object.freeze(Object.fromEntries(['fr','en'].map(lang=>{
  const entries=input[lang];
  if(!entries||typeof entries!=='object'||Array.isArray(entries)||Object.keys(entries).some(k=>!slugs.includes(k)))throw Error('Unknown expertise');
  return [lang,Object.freeze(Object.fromEntries(slugs.filter(k=>Object.hasOwn(entries,k)).map(slug=>{
   const v=entries[slug];
   if(!exact(v,Object.keys(limits)))throw Error('Invalid expertise editorial fields');
   return [slug,Object.freeze(Object.fromEntries(Object.entries(limits).map(([key,max])=>{
    const text=v[key];
    if(typeof text!=='string'||!text.trim()||text!==text.trim()||Array.from(text).length>max||/[\p{Cc}\p{Cf}<>]/u.test(text))throw Error('Invalid expertise editorial text: '+slug+'.'+key);
    return [key,text];
   })))];
  })))];
 })));
}
export function resolveExpertiseEditorial(original,slug,lang,content){
 const [title,description,benefit,scope,deliverables]=original;
 const custom=content?.[lang]?.[slug];
 return custom?[title,custom.description,custom.benefit,custom.scope,custom.deliverables]:[title,description,benefit,scope,deliverables];
}
