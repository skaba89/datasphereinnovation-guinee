import {randomBytes,createHash} from 'node:crypto';
import {cmsPermissions,requireCmsPermission} from './public-cms-permissions.mjs';
const digest=token=>createHash('sha256').update(token).digest('hex');
const tokenValid=token=>typeof token==='string'&&/^[a-f0-9]{64}$/.test(token);
export function createCmsSessionStore({clock=Date.now,absoluteMs=8*3600000,idleMs=30*60000,maxSessions=1000}={}){
 if(typeof clock!=='function'||![absoluteMs,idleMs,maxSessions].every(Number.isSafeInteger)||idleMs<1||absoluteMs<idleMs||absoluteMs>86400000||maxSessions<1||maxSessions>10000)throw Error('Invalid session policy');
 const sessions=new Map();
 function now(){const value=clock();if(!Number.isSafeInteger(value)||value<0)throw Error('Invalid clock');return value;}
 function expired(s,t){return t<s.lastSeen||t>=s.createdAt+absoluteMs||t>=s.lastSeen+idleMs;}
 function sweep(t){for(const [key,s] of sessions)if(expired(s,t))sessions.delete(key);}
 return Object.freeze({
 // Call only after actual server-side authentication. Never accept an actor supplied by an untrusted client.
 issue(actor){if(typeof actor?.id!=='string'||!/^[a-zA-Z0-9_-]{1,128}$/.test(actor.id)||!cmsPermissions(actor.role).length)throw Error('Invalid actor');
 const t=now();sweep(t);if(sessions.size>=maxSessions)throw Error('Session capacity');
 const token=randomBytes(32).toString('hex');sessions.set(digest(token),{id:actor.id,role:actor.role,createdAt:t,lastSeen:t});return token;},
 require(token,action){if(!tokenValid(token))throw Error('Session denied');const key=digest(token),s=sessions.get(key),t=now();if(!s||expired(s,t)){sessions.delete(key);throw Error('Session denied');}
 requireCmsPermission(s.role,action);s.lastSeen=t;return Object.freeze({id:s.id,role:s.role});},
 revoke(token){return tokenValid(token)&&sessions.delete(digest(token));},
 revokeActor(actorId){for(const [key,s] of sessions)if(s.id===actorId)sessions.delete(key);},
 count(){sweep(now());return sessions.size;}
 });
}
