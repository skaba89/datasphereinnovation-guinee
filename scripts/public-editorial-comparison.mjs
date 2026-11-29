import {verifyDesignDraft} from './public-design-draft.mjs';
import {readDesign} from './public-design-store.mjs';

// Compare explicit overrides, not rendered defaults. No writes or publication.
export function compareEditorialDrafts(before,after,items){
 const left=verifyDesignDraft(before,items),right=verifyDesignDraft(after,items);
 if(left.schema_version!==6||right.schema_version!==6)throw Error('Expected two V6 drafts');
 const changes=[];
 const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
 const pointer=parts=>'/'+parts.map(k=>k.replaceAll('~','~0').replaceAll('/','~1')).join('/');
 function walk(a,b,parts){
  if(a===undefined&&object(b)||b===undefined&&object(a)||object(a)&&object(b)){
   const keys=[...new Set([...Object.keys(a??{}),...Object.keys(b??{})])].sort();
   for(const k of keys)walk(a&&Object.hasOwn(a,k)?a[k]:undefined,b&&Object.hasOwn(b,k)?b[k]:undefined,[...parts,k]);
   return;
  }
  if(JSON.stringify(a)===JSON.stringify(b))return;
  const kind=a===undefined?'added':b===undefined?'removed':'modified';
  changes.push({engine:parts[0],path:pointer(parts),kind,...(a===undefined?{}:{before:a}),...(b===undefined?{}:{after:b})});
 }
 walk(left.editorial,right.editorial,[]);
 const counts={added:0,modified:0,removed:0};
 for(const change of changes)counts[change.kind]++;
 return {before_id:left.id,after_id:right.id,scope:'editorial_overrides',counts,total:changes.length,changes,publication_authorized:false};
}
export function compareStoredEditorial(root,beforeId,afterId,items){
 return compareEditorialDrafts(readDesign(root,beforeId,items),readDesign(root,afterId,items),items);
}
