// Local operator tool: inspection or isolated preview, no deployment.
import path from 'node:path';
import {readDraft,listDrafts,compareDrafts} from './public-theme-library.mjs';
import {build} from './build-public-site.mjs';
const [action,dir,...args]=process.argv.slice(2);
if(!dir)throw Error('Usage: theme-library.mjs list|show|compare|preview PRIVATE_DIR [ID] [SECOND_ID|NEW_DIRECTORY]');
const root=path.resolve(dir);
let result;
if(action==='list'&&args.length===0)result=listDrafts(root);
else if(action==='show'&&args.length===1)result=readDraft(root,args[0]);
else if(action==='compare'&&args.length===2)result=compareDrafts(readDraft(root,args[0]),readDraft(root,args[1]));
else if(action==='preview'&&args.length===2){
 const draft=readDraft(root,args[0]);
 const count=build(path.resolve(args[1]),'contact@dsig-consulting.com',{customPalette:draft.colors});
 result={id:draft.id,indexable_pages:count,mode:'LOCAL_DRAFT',publication_authorized:false};
}else throw Error('Invalid theme library command');
console.log(JSON.stringify(result,null,2));
