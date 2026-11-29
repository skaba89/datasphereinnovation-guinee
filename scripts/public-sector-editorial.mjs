// Bilingual sector copy; identifiers, titles, related expertise and links remain fixed.
import {sectors} from './sector-content.mjs';
export const sectorEditorialSlugs=Object.freeze(sectors.map(s=>s.slug));
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
function text(value,max){
 if(typeof value!=='string'||!value.trim()||value!==value.trim()||Array.from(value).length>max||/[\p{Cc}\p{Cf}<>]/u.test(value))throw Error('Invalid sector editorial text');
 return value;
}
export function requireSectorEditorial(input){
 if(!exact(input,['fr','en']))throw Error('Expected bilingual sector editorial content');
 return Object.freeze(Object.fromEntries(['fr','en'].map(lang=>{
  const entries=input[lang];
  if(!entries||typeof entries!=='object'||Array.isArray(entries)||Object.keys(entries).some(k=>!sectorEditorialSlugs.includes(k)))throw Error('Unknown sector');
  return [lang,Object.freeze(Object.fromEntries(sectorEditorialSlugs.filter(k=>Object.hasOwn(entries,k)).map(slug=>{
   const v=entries[slug];
   if(!exact(v,['description','sections'])||!Array.isArray(v.sections)||v.sections.length!==5)throw Error('Invalid sector editorial fields');
   return [slug,Object.freeze({description:text(v.description,320),sections:Object.freeze(v.sections.map(pair=>{
    if(!Array.isArray(pair)||pair.length!==2)throw Error('Invalid sector section');
    return Object.freeze([text(pair[0],100),text(pair[1],500)]);
   }))})];
  })))];
 })));
}
export function resolveSectorEditorial(sector,lang,content){
 const original=sector[lang],custom=content?.[lang]?.[sector.slug];
 return custom?{...original,description:custom.description,sections:custom.sections}:original;
}
