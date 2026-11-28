// Save an immutable local draft, never a published configuration.
import fs from 'node:fs';
import path from 'node:path';
import {createThemeDraft,verifyThemeDraft} from './public-theme-drafts.mjs';
if(process.argv.length!==4)throw Error('Usage: node scripts/save-public-theme-draft.mjs PALETTE.json PRIVATE_DRAFT_DIRECTORY');
const input=path.resolve(process.argv[2]);
if(fs.statSync(input).size>4096)throw Error('Palette file too large');
const draft=createThemeDraft(JSON.parse(fs.readFileSync(input,'utf8')));
const dir=path.resolve(process.argv[3]);
fs.mkdirSync(dir,{recursive:true,mode:0o700});
const target=path.join(dir,draft.id+'.json');
try{fs.writeFileSync(target,JSON.stringify(draft,null,2)+'\n',{flag:'wx',mode:0o600});}
catch(error){
 if(error.code!=='EEXIST')throw error;
 if(fs.lstatSync(target).isSymbolicLink()||fs.statSync(target).size>8192)throw Error('Invalid existing draft file');
 verifyThemeDraft(JSON.parse(fs.readFileSync(target,'utf8')));
}
console.log(JSON.stringify({id:draft.id,status:'DRAFT',publication_authorized:false},null,2));
