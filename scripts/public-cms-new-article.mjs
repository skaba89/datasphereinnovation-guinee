import {posts} from './blog-content.mjs';
const known=new Set(posts.map(p=>p.slug));
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
function plain(v,max){if(typeof v!=='string'||!v.trim()||v!==v.trim()||Array.from(v).length>max||/[<>\u0000-\u001f\u007f]/.test(v))throw Error('Invalid article text');return v;}
function language(v){
 if(!exact(v,['title','description','sections'])||!Array.isArray(v.sections)||v.sections.length<1||v.sections.length>12)throw Error('Invalid article language');
 const sections=v.sections.map(pair=>{if(!Array.isArray(pair)||pair.length!==2)throw Error('Invalid section');return [plain(pair[0],100),plain(pair[1],800)];});
 const headings=sections.map(([heading])=>heading.normalize('NFC').toLocaleLowerCase().replace(/\s+/gu,' '));
 if(new Set(headings).size!==headings.length)throw Error('Duplicate section heading');
 return {title:plain(v.title,140),description:plain(v.description,320),sections};
}
export function requireNewArticleDraft(input){
 if(!exact(input,['slug','fr','en'])||typeof input.slug!=='string'||!/^article-[a-z0-9]+(?:-[a-z0-9]+)*$/.test(input.slug)||input.slug.length>100||known.has(input.slug))throw Error('Invalid new article slug');
 return {schema_version:1,slug:input.slug,fr:language(input.fr),en:language(input.en),publication_authorized:false};
}
