import {randomBytes} from 'node:crypto';
import {hashCmsPassword,verifyCmsPassword} from './public-cms-password.mjs';
import {sessionCookie} from './public-cms-http-security.mjs';
export async function createCmsAuthService({accounts,throttle,sessions,csrf,mfa=null}){
 if(mfa!==null&&typeof mfa.verify!=='function')throw Error('Invalid MFA verifier');
 const dummy=await hashCmsPassword(randomBytes(32).toString('hex'));
 return Object.freeze({
 async login({id,password,source,otp}={}){
  if(typeof id!=='string'||!/^[a-zA-Z0-9_-]{1,128}$/.test(id)||!throttle.reserve(id,source))return null;
  const account=accounts.lookup(id);
  const ok=await verifyCmsPassword(password,account?.active?account.password_hash:dummy);
  if(!ok||!account?.active)return null;
  if(mfa!==null&&await mfa.verify(account.id,otp)!==true)return null;
  const token=sessions.issue({id:account.id,role:account.role});
  return Object.freeze({cookie:sessionCookie(token),csrf:csrf.issue(token),actor:Object.freeze({id:account.id,role:account.role}),publication_authorized:false});
 }
 });
}
