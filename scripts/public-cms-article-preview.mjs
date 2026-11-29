import {requireNewArticleDraft} from './public-cms-new-article.mjs';
export function prepareArticlePreview(input,locale){
 if(!['fr','en'].includes(locale))throw Error('Invalid preview locale');
 const draft=requireNewArticleDraft(input),content=draft[locale];
 return {slug:draft.slug,locale,title:content.title,description:content.description,sections:content.sections.map(([title,text])=>({title,text})),robots:'noindex,nofollow',publication_authorized:false};
}
