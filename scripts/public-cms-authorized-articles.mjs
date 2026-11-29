import {authorizeCmsRequest} from './public-cms-request-authorization.mjs';
import {saveNewArticle,readNewArticle} from './public-cms-new-article-store.mjs';
import {listArticleDraftVersions} from './public-cms-article-index.mjs';
const reply=(status,body)=>({status,headers:{'Cache-Control':'no-store','Content-Type':'application/json','X-Content-Type-Options':'nosniff'},body});
export function createAuthorizedArticleHandler({root,sessions,accounts,csrf,origin}){
 const ctx={sessions,accounts,csrf,origin};
 return function handle({path,method,headers,body}){
 const match=typeof path==='string'&&/^\/api\/cms\/articles\/([a-f0-9]{64})$/.exec(path);
 const base=path==='/api/cms/articles';
 if(!base&&!match)return reply(404,{error:'Not found'});
 if(!(method==='GET'||(base&&method==='POST')))return reply(405,{error:'Method denied'});
 try{authorizeCmsRequest({headers,method,action:method==='POST'?'draft:edit':'draft:read'},ctx);}catch{return reply(403,{error:'Access denied'});}
 if(method==='POST'){
 if(typeof body!=='string'||Buffer.byteLength(body)>128*1024)return reply(413,{error:'Invalid body'});
 let input;try{input=JSON.parse(body);}catch{return reply(400,{error:'Invalid body'});}
 try{return reply(201,saveNewArticle(root,input));}catch{return reply(400,{error:'Draft rejected'});}
 }
 try{return reply(200,match?readNewArticle(root,match[1]):listArticleDraftVersions(root));}catch{return reply(404,{error:'Draft unavailable'});}
 };
}
