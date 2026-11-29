// Existing articles only. Preserve slugs, author attribution and related expertise.
import {posts} from './blog-content.mjs';
export const blogEditorialSlugs=Object.freeze(posts.map(p=>p.slug));
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
function text(value,max){
 if(typeof value!=='string'||!value.trim()||value!==value.trim()||Array.from(value).length>max||/[\p{Cc}\p{Cf}<>]/u.test(value))throw Error('Invalid blog editorial text');
 return value;
}
export function requireBlogEditorial(input){
 if(!exact(input,['fr','en']))throw Error('Expected bilingual blog editorial content');
 return Object.freeze(Object.fromEntries(['fr','en'].map(lang=>{
  const entries=input[lang];
  if(!entries||typeof entries!=='object'||Array.isArray(entries)||Object.keys(entries).some(k=>!blogEditorialSlugs.includes(k)))throw Error('Unknown blog article');
  return [lang,Object.freeze(Object.fromEntries(blogEditorialSlugs.filter(k=>Object.hasOwn(entries,k)).map(slug=>{
   const v=entries[slug];
   const original=posts.find(p=>p.slug===slug)[lang];
   if(!exact(v,['title','description','sections'])||!Array.isArray(v.sections)||v.sections.length!==original.sections.length)throw Error('Invalid blog editorial fields');
   return [slug,Object.freeze({title:text(v.title,140),description:text(v.description,320),sections:Object.freeze(v.sections.map(pair=>{
    if(!Array.isArray(pair)||pair.length!==2)throw Error('Invalid blog section');
    return Object.freeze([text(pair[0],100),text(pair[1],800)]);
   }))})];
  })))];
 })));
}
export function resolveBlogEditorial(post,lang,content){
 return content?.[lang]?.[post.slug]??post[lang];
}
