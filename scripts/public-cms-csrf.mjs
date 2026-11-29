import {createHmac,timingSafeEqual} from 'node:crypto';
const valid=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
export function createCmsCsrfProtection(secret){
 if(!Buffer.isBuffer(secret)||secret.length!==32)throw Error('Expected 32-byte CSRF secret');
 const key=Buffer.from(secret);
 function issue(sessionToken){
 if(!valid(sessionToken))throw Error('Invalid session token');
 return createHmac('sha256',key).update('dsig-cms-csrf-v1:'+sessionToken).digest('hex');
 }
 return Object.freeze({issue,verify(sessionToken,token){return valid(sessionToken)&&valid(token)&&timingSafeEqual(Buffer.from(issue(sessionToken),'hex'),Buffer.from(token,'hex'));}});
}
