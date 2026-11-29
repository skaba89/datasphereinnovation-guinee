import {readDesign} from './public-design-store.mjs';
import {designFromConfig} from './public-design-config.mjs';
import {planDesignRestore} from './public-design-restore-plan.mjs';
// Prepare a fresh configuration only. Never overwrite a draft or publish.
export function prepareRestoreConfig(root,currentId,targetId,items){
 const plan=planDesignRestore(root,currentId,targetId,items);
 const target=readDesign(root,targetId,items);
 if(target.schema_version!==6)throw Error('Expected V6 restoration target');
 const config={colors:target.theme?.colors??null,assignments:target.media.map(({slot,mediaId})=>({slot,mediaId})),typography:target.typography,spacing:target.spacing,homeOrder:target.homeOrder,navigationOrder:target.navigationOrder,submenuOrder:target.submenuOrder,editorial:target.editorial};
 const roundtrip=designFromConfig(config,items);
 if(roundtrip.id!==target.id)throw Error('Restoration configuration integrity mismatch');
 return {plan,config,publication_authorized:false};
}
