// Bilingual commercial descriptions, deliverables and indicative examples only.
import {offers,offerUseCases} from './offer-content.mjs';
export const offerEditorialSlugs=Object.freeze(offers.map(o=>o.slug));
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
function text(value,max){
 if(typeof value!=='string'||!value.trim()||value!==value.trim()||Array.from(value).length>max||/[\p{Cc}\p{Cf}<>]/u.test(value))throw Error('Invalid offer editorial text');
 return value;
}
export function requireOfferEditorial(input){
 if(!exact(input,['fr','en']))throw Error('Expected bilingual offer editorial content');
 return Object.freeze(Object.fromEntries(['fr','en'].map(lang=>{
  const entries=input[lang];
  if(!entries||typeof entries!=='object'||Array.isArray(entries)||Object.keys(entries).some(k=>!offerEditorialSlugs.includes(k)))throw Error('Unknown offer');
  return [lang,Object.freeze(Object.fromEntries(offerEditorialSlugs.filter(k=>Object.hasOwn(entries,k)).map(slug=>{
   const v=entries[slug];
   if(!exact(v,['description','deliverables','examples'])||!Array.isArray(v.examples)||v.examples.length!==3)throw Error('Invalid offer editorial fields');
   return [slug,Object.freeze({description:text(v.description,320),deliverables:text(v.deliverables,400),examples:Object.freeze(v.examples.map(x=>text(x,150)))})];
  })))];
 })));
}
export function resolveOfferEditorial(offer,lang,content){
 const [name,description,deliverables]=offer[lang];
 const examples=offerUseCases[offer.slug]?.[lang];
 const custom=content?.[lang]?.[offer.slug];
 return {name,description:custom?.description??description,deliverables:custom?.deliverables??deliverables,examples:custom?.examples??examples};
}
