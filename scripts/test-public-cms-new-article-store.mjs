import assert from 'node:assert/strict';
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';
import {saveNewArticle,readNewArticle} from './public-cms-new-article-store.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-article-'));
const content={title:'Titre',description:'Description',sections:[['Section','Texte']]},input={slug:'article-test',fr:content,en:content};
try{const a=saveNewArticle(root,input);assert.equal(a.publication_authorized,false);assert.deepEqual(readNewArticle(root,a.id),a);assert.equal(saveNewArticle(root,input).id,a.id);
 const b=saveNewArticle(root,{...input,fr:{...content,title:'Autre'}});assert.notEqual(a.id,b.id);
 assert.throws(()=>readNewArticle(root,'../x'));assert.throws(()=>saveNewArticle(root,{...input,en:null}));
 const file=path.join(root,a.id+'.json');assert.equal(fs.statSync(file).mode&0o077,0);fs.writeFileSync(file,'{}');assert.throws(()=>readNewArticle(root,a.id));assert.throws(()=>saveNewArticle(root,input));
}finally{fs.rmSync(root,{recursive:true,force:true});}
