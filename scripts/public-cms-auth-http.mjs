import {readSessionCookie,clearSessionCookie,requireCmsMutationOrigin} from './public-cms-http-security.mjs';
import {authorizeCmsRequest} from './public-cms-request-authorization.mjs';
const reply=(status,body,cookie)=>({status,headers:{'Cache-Control':'no-store','Content-Type':'application/json','X-Content-Type-Options':'nosniff',...(cookie?{'Set-Cookie':cookie}:{})},body});
export function createCmsAuthHttpHandler({service,sessions,accounts,csrf,origin}){
 const configured=new URL(origin);
 if(configured.protocol!=='https:'||configured.origin!==origin)throw Error('Invalid CMS origin');
 return async function handle({path,method,headers,body,source}){
  if(!['/api/cms/login','/api/cms/logout','/api/cms/session'].includes(path))return reply(404,{error:'Not found'});
  if(path==='/api/cms/session'){
   if(method!=='GET')return reply(405,{error:'Method denied'});
   try{const actor=authorizeCmsRequest({headers,method,action:'draft:read'},{sessions,accounts,csrf,origin});return reply(200,{actor,csrf:csrf.issue(readSessionCookie(headers.cookie)),publication_authorized:false});}
   catch{return reply(401,{error:'Access denied'});}
  }
  if(method!=='POST')return reply(405,{error:'Method denied'});
  try{requireCmsMutationOrigin(headers,origin);}catch{return reply(403,{error:'Access denied'});}
  if(typeof body!=='string'||Buffer.byteLength(body)>4096)return reply(413,{error:'Invalid body'});
  let input;try{input=JSON.parse(body);}catch{return reply(400,{error:'Invalid body'});}
  if(!input||typeof input!=='object'||Array.isArray(input))return reply(400,{error:'Invalid body'});
  if(path==='/api/cms/logout'){
   const token=readSessionCookie(headers.cookie);
   if(Object.keys(input).length||!token||!csrf.verify(token,headers['x-dsig-csrf']))return reply(403,{error:'Access denied'});
   sessions.revoke(token);return reply(200,{publication_authorized:false},clearSessionCookie());
  }
  if(![2,3].includes(Object.keys(input).length)||Object.keys(input).some(k=>!['id','password','otp'].includes(k))||(Object.hasOwn(input,'otp')&&(typeof input.otp!=='string'||!/^\d{6}$/.test(input.otp)))||!Object.hasOwn(input,'id')||!Object.hasOwn(input,'password')||typeof input.id!=='string'||typeof input.password!=='string')return reply(400,{error:'Invalid body'});
  try{
   const result=await service.login({id:input.id,password:input.password,otp:input.otp,source});
   if(!result)return reply(401,{error:'Access denied'});
   const previous=readSessionCookie(headers.cookie);if(previous)sessions.revoke(previous);
   return reply(200,{actor:result.actor,csrf:result.csrf,publication_authorized:false},result.cookie);
  }catch{return reply(503,{error:'Service unavailable'});}
 };
}
