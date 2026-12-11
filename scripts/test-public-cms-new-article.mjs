import assert from 'node:assert/strict';
import {requireNewArticleDraft} from './public-cms-new-article.mjs';
const fr={title:'Titre',description:'Description',sections:[['Section','Texte']]},en={title:'Title',description:'Description',sections:[['Section','Text']]},draft={slug:'article-data-test',fr,en};
const result=requireNewArticleDraft(draft);assert.equal(result.publication_authorized,false);assert.deepEqual(result.fr,fr);assert.notEqual(result.fr,fr);
for(const input of [{...draft,slug:'data-engineering-guinee'},{...draft,slug:'article-../x'},{...draft,en:null},{...draft,publication_authorized:true},{...draft,fr:{...fr,title:'<script>'}},{...draft,fr:{...fr,sections:[]}},{...draft,fr:{...fr,description:'a'.repeat(321)}}])assert.throws(()=>requireNewArticleDraft(input));

assert.throws(()=>requireNewArticleDraft({...draft,fr:{...fr,sections:[['Équipe','A'],['E\u0301QUIPE','B']]}}));
assert.equal(requireNewArticleDraft(draft).publication_authorized,false);
