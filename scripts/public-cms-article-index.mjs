import fs from 'node:fs';
import {readNewArticle,saveNewArticle} from './public-cms-new-article-store.mjs';
export function listArticleDraftVersions(root){
 const st=fs.lstatSync(root);if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected private article directory');
 const files=fs.readdirSync(root).filter(name=>/^[a-f0-9]{64}\.json$/.test(name)).sort();
 if(files.length>2000)throw Error('Article index capacity exceeded');
 const groups=new Map();
 for(const file of files){const draft=readNewArticle(root,file.slice(0,-5));const group=groups.get(draft.slug)??[];group.push({id:draft.id,fr_title:draft.fr.title,en_title:draft.en.title});groups.set(draft.slug,group);}
 return {articles:[...groups].sort(([a],[b])=>a.localeCompare(b,'en')).map(([slug,versions])=>({slug,versions})),publication_authorized:false};
}
export function prepareArticleRestore(root,currentId,targetId){
 const current=readNewArticle(root,currentId),target=readNewArticle(root,targetId);
 if(current.slug!==target.slug)throw Error('Article slug mismatch');
 return {current_id:current.id,target_id:target.id,slug:target.slug,no_change:current.id===target.id,config:{slug:target.slug,fr:target.fr,en:target.en},requires_human_review:true,publication_authorized:false};
}
