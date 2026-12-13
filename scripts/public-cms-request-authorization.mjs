import {readSessionCookie,requireCmsMutationOrigin} from './public-cms-http-security.mjs';
const read=new Set(['draft:read','draft:compare','audit:read']);
const write=new Set(['draft:edit','draft:preview','draft:submit','draft:review','draft:restore-plan','release:export','users:manage']);
export function authorizeCmsRequest({headers,method,action},{sessions,accounts,csrf,origin}){
 const mutation=write.has(action);
 if(!(mutation?method==='POST':read.has(action)&&method==='GET'))throw Error('CMS request denied');
 const token=readSessionCookie(headers?.cookie);
 if(!token)throw Error('CMS request denied');
 if(mutation){requireCmsMutationOrigin(headers,origin);if(!csrf.verify(token,headers['x-dsig-csrf']))throw Error('CMS request denied');}
 const actor=sessions.require(token,action),account=accounts.lookup(actor.id);
 if(!account?.active||account.role!==actor.role){sessions.revoke(token);throw Error('CMS request denied');}
 return actor;
}
