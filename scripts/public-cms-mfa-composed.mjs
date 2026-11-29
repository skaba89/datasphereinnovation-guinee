import {createMfaEnvelope} from './public-cms-mfa-envelope.mjs';
import {createMfaRegistry} from './public-cms-mfa-registry.mjs';
import {createCmsTotpVerifier} from './public-cms-totp.mjs';
import {reserveMfaCounter} from './public-cms-mfa-replay-ledger.mjs';
import fs from 'node:fs';
export function createPersistentCmsMfa({registryRoot,replayRoot,key,keyId,clock=Date.now}){
 const st=fs.lstatSync(replayRoot);if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected private replay directory');
 if(fs.realpathSync(registryRoot)===fs.realpathSync(replayRoot))throw Error('Separate MFA directories required');
 const registry=createMfaRegistry(registryRoot,createMfaEnvelope(key,keyId));
 const verifier=createCmsTotpVerifier({clock,reserveCounter:(actor,counter)=>reserveMfaCounter(replayRoot,actor,counter)});
 return Object.freeze({verify(actor,otp){
 if(typeof actor!=='string'||!/^[a-zA-Z0-9_-]{1,128}$/.test(actor)||typeof otp!=='string'||!/^\d{6}$/.test(otp))return false;
 const secret=registry.lookup(actor);if(!secret)return false;
 try{return verifier.verify(actor,secret,otp);}finally{secret.fill(0);}
 }});
}
