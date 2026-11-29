import assert from 'node:assert/strict';import fs from 'node:fs';import os from 'node:os';import path from 'node:path';
import {createAuthorizedArticleHandler} from './public-cms-authorized-articles.mjs';
import {createCmsSessionStore} from './public-cms-session-store.mjs';
import {createCmsCsrfProtection} from './public-cms-csrf.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-auth-articles-'));
try{
 const sessions=createCmsSessionStore(),csrf=createCmsCsrfProtection(Buffer.alloc(32,1)),origin='https://cms.example.test';
 const roles={alice:'editor',bob:'viewer'},accounts={lookup:id=>roles[id]?{active:true,role:roles[id]}:null};
 const handle=createAuthorizedArticleHandler({root,sessions,accounts,csrf,origin});
 const headers=id=>{const token=sessions.issue({id,role:roles[id]});return {cookie:'__Host-dsig_cms='+token,origin,'content-type':'application/json','x-dsig-csrf':csrf.issue(token)};};
 const lang={title:'Titre',description:'Description',sections:[['Section','Texte']]},body=JSON.stringify({slug:'article-test',fr:lang,en:lang}),request={path:'/api/cms/articles',method:'POST',body};
 const editor=headers('alice'),viewer=headers('bob');
 assert.equal(handle({...request,headers:{}}).status,403);
 assert.equal(handle({...request,headers:viewer}).status,403);
 assert.equal(handle({...request,headers:{...editor,'x-dsig-csrf':'bad'}}).status,403);
 assert.deepEqual(fs.readdirSync(root),[]);
 const result=handle({...request,headers:editor});assert.equal(result.status,201);assert.equal(result.body.publication_authorized,false);
 assert.equal(handle({path:request.path,method:'GET',headers:viewer}).status,200);
 assert.equal(handle({path:request.path+'/'+result.body.id,method:'GET',headers:viewer}).body.id,result.body.id);
 assert.equal(handle({...request,path:'/api/cms/publish',headers:editor}).status,404);
}finally{fs.rmSync(root,{recursive:true,force:true});}
