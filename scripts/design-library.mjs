import {listDesigns,compareDesigns} from './public-design-library.mjs';
import {readDesign} from './public-design-store.mjs';
import {listMedia} from './public-media-store.mjs';
import {previewDesign} from './public-design-preview.mjs';
const [action,root,inventory,...args]=process.argv.slice(2);
const counts={list:0,show:1,compare:2,preview:3};
if(!Object.hasOwn(counts,action)||!root||!inventory||args.length!==counts[action])throw Error('Usage: node scripts/design-library.mjs list|show|compare|preview PRIVATE_DESIGN_DIR PRIVATE_MEDIA_STORE [ID] [SECOND_ID | PROCESSED_ROOT NEW_PREVIEW_DIR]');
const items=listMedia(inventory);
const get=id=>readDesign(root,id,items);
let result;
switch(action){
 case 'list':result=listDesigns(root,items);break;
 case 'show':result=get(args[0]);break;
 case 'compare':result=compareDesigns(get(args[0]),get(args[1]),items);break;
 case 'preview':result=previewDesign(inventory,args[1],get(args[0]),args[2]);break;
}
console.log(JSON.stringify(result,null,2));
