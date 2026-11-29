import assert from 'node:assert/strict';import fs from 'node:fs';import os from 'node:os';import path from 'node:path';
import {saveNewArticle} from './public-cms-new-article-store.mjs';
import {listArticleDraftVersions,prepareArticleRestore} from './public-cms-article-index.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-index-')),lang={title:'Titre',description:'Description',sections:[['Section','Texte']]},input={slug:'article-test',fr:lang,en:lang};
try{assert.deepEqual(listArticleDraftVersions(root).articles,[]);
 const a=saveNewArticle(root,input),b=saveNewArticle(root,{...input,fr:{...lang,title:'Autre'}}),c=saveNewArticle(root,{...input,slug:'article-other'});
 const index=listArticleDraftVersions(root);assert.equal(index.articles.length,2);assert.equal(index.articles.find(x=>x.slug===input.slug).versions.length,2);
 const plan=prepareArticleRestore(root,b.id,a.id);assert.deepEqual(plan.config,input);assert.equal(plan.publication_authorized,false);assert.equal(plan.requires_human_review,true);
 assert.throws(()=>prepareArticleRestore(root,a.id,c.id));fs.writeFileSync(path.join(root,a.id+'.json'),'{}');assert.throws(()=>listArticleDraftVersions(root));
}finally{fs.rmSync(root,{recursive:true,force:true});}
