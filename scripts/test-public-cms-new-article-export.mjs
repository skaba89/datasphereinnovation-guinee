import assert from 'node:assert/strict';
import {prepareArticleFormExport} from './public-cms-new-article-export.mjs';
import {requireNewArticleDraft} from './public-cms-new-article.mjs';
const fr={title:' Titre ',description:'Description',sections:[{title:'Section',content:'Texte'}]},en={title:'Title',description:'Description',sections:[{title:'Section',content:'Text'}]};
const result=prepareArticleFormExport({slug:'article-test',fr,en});
assert.equal(result.filename,'article-test.json');assert.equal(result.publication_authorized,false);
assert.equal(requireNewArticleDraft(JSON.parse(result.json)).fr.title,'Titre');
assert.throws(()=>prepareArticleFormExport({slug:'../x',fr,en}));
assert.throws(()=>prepareArticleFormExport({slug:'article-test',fr,en:{...en,sections:[]}}));
