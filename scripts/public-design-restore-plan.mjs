import {readDesign} from './public-design-store.mjs';
import {compareDesigns} from './public-design-library.mjs';
import {compareEditorialDrafts} from './public-editorial-comparison.mjs';
// A plan is informational only; never mutates drafts or authorizes publication.
export function planDesignRestore(root,currentId,targetId,items){
 const current=readDesign(root,currentId,items),target=readDesign(root,targetId,items);
 return {current_id:current.id,target_id:target.id,no_change:current.id===target.id,
  target_schema_version:target.schema_version,
  design_changes:compareDesigns(current,target,items),
  editorial_changes:current.schema_version===6&&target.schema_version===6?compareEditorialDrafts(current,target,items):null,
  requires_human_review:true,publication_authorized:false};
}
