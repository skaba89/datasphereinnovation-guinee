import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createThemeDraft} from './public-theme-drafts.mjs';
import {readDraft,listDrafts,compareDrafts} from './public-theme-library.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-theme-library-'));
try{
 const a=createThemeDraft({night:'#102C26',primary:'#245B43',accent:'#006E69',gold:'#C6A467',surface:'#F1F6F2'});
 const b=createThemeDraft({...a.colors,gold:'#FFFFFF'});
 for(const d of [a,b])fs.writeFileSync(path.join(root,d.id+'.json'),JSON.stringify(d));
 assert.equal(listDrafts(root).length,2);
 assert.deepEqual(readDraft(root,a.id),a);
 assert.deepEqual(compareDrafts(a,b).filter(x=>x.changed).map(x=>x.role),['gold']);
 assert.throws(()=>readDraft(root,'../secret'));
 const fake='0'.repeat(64);
 fs.writeFileSync(path.join(root,fake+'.json'),JSON.stringify(a));
 assert.throws(()=>readDraft(root,fake));
 fs.unlinkSync(path.join(root,fake+'.json'));
 fs.symlinkSync(path.join(root,a.id+'.json'),path.join(root,fake+'.json'));
 assert.throws(()=>readDraft(root,fake));
}finally{fs.rmSync(root,{recursive:true,force:true});}
console.log('Public theme library PASS');
