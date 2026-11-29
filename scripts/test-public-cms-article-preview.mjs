import assert from 'node:assert/strict';
import {prepareArticlePreview} from './public-cms-article-preview.mjs';
const fr={title:'Titre',description:'Résumé',sections:[['Section','Texte']]},en={title:'Title',description:'Summary',sections:[['Section','Text']]},input={slug:'article-preview',fr,en};
assert.equal(prepareArticlePreview(input,'fr').title,'Titre');
const result=prepareArticlePreview(input,'en');assert.equal(result.title,'Title');assert.deepEqual(result.sections,[{title:'Section',text:'Text'}]);assert.equal(result.publication_authorized,false);assert.equal(result.robots,'noindex,nofollow');
assert.throws(()=>prepareArticlePreview(input,'es'));assert.throws(()=>prepareArticlePreview({...input,fr:{...fr,title:'<script>'}},'en'));
