// Public-only placement contract. Draft assignments never authorize publication.
import {sectors} from './sector-content.mjs';
import {publicSolutionFamilies} from './public-solution-families.mjs';
import fs from 'node:fs';
import vm from 'node:vm';
const expertiseSource=fs.readFileSync(new URL('../dist/expertise.js',import.meta.url),'utf8');
const expertiseContext=vm.createContext({document:{documentElement:{lang:'fr'},querySelector:()=>null}});
const expertiseSlugs=vm.runInContext(expertiseSource+'\n;expertiseGroups.flatMap(group=>group.items.map(item=>expertiseId(item[1])))',expertiseContext);
const expertiseSlots=Object.fromEntries(expertiseSlugs.map(slug=>{
 if(!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug))throw Error('Invalid expertise slug');
 return ['expertise-'+slug,Object.freeze({pages:Object.freeze(['expertise-'+slug+'.html','expertise-en-'+slug+'.html']),kind:'photo',current:null})];
}));
if(Object.keys(expertiseSlots).length!==expertiseSlugs.length)throw Error('Duplicate expertise slots');
const sectorSlots=Object.fromEntries(sectors.map(({slug})=>{
 if(!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug))throw Error('Invalid sector slug');
 return ['sector-'+slug,Object.freeze({pages:Object.freeze(['secteurs-'+slug+'.html','sectors-'+slug+'.html']),kind:'sector',current:null})];
}));
if(Object.keys(sectorSlots).length!==sectors.length)throw Error('Duplicate sector slots');
const solutionSlots=Object.fromEntries(publicSolutionFamilies.map(({sector})=>{
 if(!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(sector)||!sectors.some(s=>s.slug===sector))throw Error('Invalid solution sector');
 return ['solution-'+sector,Object.freeze({pages:Object.freeze(['offres-saas.html','offers-saas.html']),kind:'illustration',current:null})];
}));
if(Object.keys(solutionSlots).length!==publicSolutionFamilies.length)throw Error('Duplicate solution slots');
export const mediaSlots=Object.freeze({
 'home-hero':Object.freeze({pages:Object.freeze(['index.html','en.html']),kind:'hero',current:'digital-mockup.svg'}),
 ...sectorSlots,
 ...expertiseSlots,
 ...solutionSlots
});
export function validateMediaAssignments(input,items){
 if(!Array.isArray(input)||!Array.isArray(items)||input.length>Object.keys(mediaSlots).length)throw Error('Invalid media assignments');
 const seen=new Set();
 return input.map(entry=>{
  if(!entry||typeof entry!=='object'||Object.keys(entry).length!==2||!Object.hasOwn(entry,'slot')||!Object.hasOwn(entry,'mediaId')||typeof entry.slot!=='string'||typeof entry.mediaId!=='string'||!Object.hasOwn(mediaSlots,entry.slot)||seen.has(entry.slot))throw Error('Invalid or duplicate media slot');
  const candidates=items.filter(x=>x.id===entry.mediaId);
  if(candidates.length!==1)throw Error('Unknown or ambiguous media');
  const item=candidates[0],slot=mediaSlots[entry.slot];
  if(item.kind!==slot.kind||item.status!=='DRAFT'||item.publication_authorized!==false||item.rights_review!=='PENDING'||!/^[a-f0-9]{64}$/.test(item.sha256))throw Error('Incompatible media draft');
  seen.add(entry.slot);
  return Object.freeze({slot:entry.slot,mediaId:item.id,source_sha256:item.sha256,pages:slot.pages,publication_authorized:false});
 });
}
