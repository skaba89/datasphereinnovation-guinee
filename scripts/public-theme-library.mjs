// Read-only library of local public theme drafts. Never publishes a theme.
import fs from 'node:fs';
import path from 'node:path';
import {verifyThemeDraft} from './public-theme-drafts.mjs';
const idPattern=/^[0-9a-f]{64}$/;
export function readDraft(directory,id){
 if(typeof id!=='string'||!idPattern.test(id))throw Error('Invalid draft identifier');
 const target=path.join(directory,id+'.json');
 const fd=fs.openSync(target,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW);
 try{
  const stat=fs.fstatSync(fd);
  if(!stat.isFile()||stat.size>8192)throw Error('Invalid draft file');
  const record=verifyThemeDraft(JSON.parse(fs.readFileSync(fd,'utf8')));
  if(record.id!==id)throw Error('Draft filename mismatch');
  return record;
 }finally{fs.closeSync(fd);}
}
export function listDrafts(directory){
 return fs.readdirSync(directory).filter(n=>/^[0-9a-f]{64}\.json$/.test(n)).sort().map(n=>readDraft(directory,n.slice(0,-5)));
}
export function compareDrafts(left,right){
 const a=verifyThemeDraft(left),b=verifyThemeDraft(right);
 return Object.keys(a.colors).map(role=>({role,before:a.colors[role],after:b.colors[role],changed:a.colors[role]!==b.colors[role]}));
}
