// Public indicative solution families, not a catalogue of available private products.
import {publicSolutionFamilies} from './public-solution-families.mjs';
export const solutionEditorialSlugs=Object.freeze(publicSolutionFamilies.map(f=>f.sector));
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
function text(value,max){
 if(typeof value!=='string'||!value.trim()||value!==value.trim()||Array.from(value).length>max||/[\p{Cc}\p{Cf}\p{Cs}<>]/u.test(value))throw Error('Invalid solution editorial text');
 return value;
}
export function requireSolutionEditorial(input){
 if(!exact(input,['fr','en']))throw Error('Expected bilingual solution editorial content');
 return Object.freeze(Object.fromEntries(['fr','en'].map(lang=>{
  const entries=input[lang];
  if(!entries||typeof entries!=='object'||Array.isArray(entries)||Object.keys(entries).some(k=>!solutionEditorialSlugs.includes(k)))throw Error('Unknown solution family');
  return [lang,Object.freeze(Object.fromEntries(solutionEditorialSlugs.filter(k=>Object.hasOwn(entries,k)).map(slug=>{
   const v=entries[slug];
   if(!exact(v,['audience','benefit']))throw Error('Invalid solution editorial fields');
   return [slug,Object.freeze({audience:text(v.audience,160),benefit:text(v.benefit,280)})];
  })))];
 })));
}
export function resolveSolutionEditorial(family,lang,content){
 const original=family[lang],custom=content?.[lang]?.[family.sector];
 return custom?{...original,audience:custom.audience,benefit:custom.benefit}:original;
}
