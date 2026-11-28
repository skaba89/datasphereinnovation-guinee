// Public-only placement contract. Draft assignments never authorize publication.
import {sectors} from './sector-content.mjs';
const sectorSlots=Object.fromEntries(sectors.map(({slug})=>{
 if(!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug))throw Error('Invalid sector slug');
 return ['sector-'+slug,Object.freeze({pages:Object.freeze(['secteurs-'+slug+'.html','sectors-'+slug+'.html']),kind:'sector',current:null})];
}));
if(Object.keys(sectorSlots).length!==sectors.length)throw Error('Duplicate sector slots');
export const mediaSlots=Object.freeze({
 'home-hero':Object.freeze({pages:Object.freeze(['index.html','en.html']),kind:'hero',current:'digital-mockup.svg'}),
 ...sectorSlots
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
