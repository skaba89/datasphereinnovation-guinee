// Editorial text only; no HTML, URLs, legal or publication authority.
export const defaultHeroContent=Object.freeze({
 fr:Object.freeze({eyebrow:'CONSEIL · INGÉNIERIE · TECHNOLOGIES · SOLUTIONS MÉTIERS',heading:'Conseil, Data, IA et logiciels métiers',emphasis:'pour transformer vos activités.',description:'De la Data et du numérique au transport, à la logistique, à l’industrie, à la finance et aux services publics, DSIG accompagne les organisations dans la conception et la mise en œuvre de solutions adaptées.',note:'Au service des entreprises, industries et institutions en Guinée, en Afrique et à l’international.',action:'Découvrir nos secteurs'}),
 en:Object.freeze({eyebrow:'CONSULTING · ENGINEERING · TECHNOLOGY · BUSINESS SOLUTIONS',heading:'Consulting, data, AI and business software',emphasis:'for lasting business transformation.',description:'From data and digital strategy to transport, logistics, industry, finance and public services, DSIG helps organisations design and implement solutions tailored to their needs.',note:'Serving businesses, industries and institutions in Guinea, Africa and internationally.',action:'Explore our sectors'})
});
const limits=Object.freeze({eyebrow:100,heading:90,emphasis:90,description:320,note:160,action:45});
export function requireHeroContent(input){
 const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
 if(!exact(input,['fr','en']))throw Error('Expected bilingual hero content');
 return Object.freeze(Object.fromEntries(['fr','en'].map(lang=>{
  const v=input[lang];
  if(!exact(v,Object.keys(limits)))throw Error('Invalid hero fields: '+lang);
  const fields=Object.fromEntries(Object.entries(limits).map(([key,max])=>{
   const value=v[key];
   if(typeof value!=='string'||!value.trim()||value!==value.trim()||Array.from(value).length>max||/[\p{Cc}\p{Cf}\p{Cs}<>]/u.test(value))throw Error('Invalid hero text: '+lang+'.'+key);
   return [key,value];
  }));
  if(Array.from(fields.heading+' '+fields.emphasis).length>140)throw Error('Hero title too long');
  return [lang,Object.freeze(fields)];
 })));
}
