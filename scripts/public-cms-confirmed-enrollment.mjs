import {randomBytes} from 'node:crypto';
import {prepareMfaEnrollment} from './public-cms-mfa-enrollment.mjs';
import {createCmsTotpVerifier} from './public-cms-totp.mjs';
const id=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,128}$/.test(v);
export function createConfirmedMfaEnrollment({registry,clock=Date.now,ttlMs=300000,maxPending=100}){
 if(typeof clock!=='function'||!Number.isSafeInteger(ttlMs)||ttlMs<1||ttlMs>600000||!Number.isSafeInteger(maxPending)||maxPending<1||maxPending>1000)throw Error('Invalid enrollment policy');
 const pending=new Map();
 function drop(actor){const entry=pending.get(actor);if(entry)entry.secret.fill(0);pending.delete(actor);}
 function now(){const t=clock();if(!Number.isSafeInteger(t)||t<0)throw Error('Invalid clock');for(const [actor,e] of pending)if(t<e.started||t>=e.expires)drop(actor);return t;}
 return Object.freeze({
 // Actor must be obtained from an authorized server-side provisioning flow.
 begin(actor){
 if(!id(actor))throw Error('Invalid actor');const t=now(),existing=registry.lookup(actor);
 if(existing){existing.fill(0);throw Error('Already enrolled');}
 if(pending.has(actor)||pending.size>=maxPending)throw Error('Enrollment unavailable');
 const {secret,uri}=prepareMfaEnrollment(actor),challenge=randomBytes(32).toString('hex');
 pending.set(actor,{secret,challenge,started:t,expires:t+ttlMs,attempts:0});
 return {challenge,uri,publication_authorized:false};
 },
 confirm(actor,challenge,otp){
 now();const entry=pending.get(actor);
 if(!entry||entry.challenge!==challenge)return false;
 entry.attempts++;
 if(!createCmsTotpVerifier({clock}).verify(actor,entry.secret,otp)){if(entry.attempts>=3)drop(actor);return false;}
 try{registry.enroll(actor,entry.secret);return true;}finally{drop(actor);}
 }
 });
}
