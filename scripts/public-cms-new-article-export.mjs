import {requireNewArticleDraft} from './public-cms-new-article.mjs';
export function prepareArticleFormExport({slug,fr,en}){
 function language(fields){
 if(!fields||!Array.isArray(fields.sections))throw Error('Invalid article form');
 const clean=v=>typeof v==='string'?v.trim():v;
 return {title:clean(fields.title),description:clean(fields.description),sections:fields.sections.map(s=>[clean(s.title),clean(s.content)])};
 }
 const draft=requireNewArticleDraft({slug:typeof slug==='string'?slug.trim():slug,fr:language(fr),en:language(en)});
 const input={slug:draft.slug,fr:draft.fr,en:draft.en};
 return {filename:draft.slug+'.json',json:JSON.stringify(input,null,2)+'\n',publication_authorized:false};
}
