import {randomBytes,createCipheriv,createDecipheriv} from 'node:crypto';
const id=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,128}$/.test(v);
const hex=(v,n)=>typeof v==='string'&&v.length===n*2&&/^[a-f0-9]+$/.test(v);
export function createMfaEnvelope(key,keyId){
 if(!Buffer.isBuffer(key)||key.length!==32||!id(keyId))throw Error('Invalid MFA key');
 const material=Buffer.from(key);
 const aad=actor=>Buffer.from(JSON.stringify(['dsig-mfa-v1',keyId,actor]));
 return Object.freeze({
 seal(actor,secret){
 if(!id(actor)||!Buffer.isBuffer(secret)||secret.length<20||secret.length>64)throw Error('Invalid MFA secret');
 const nonce=randomBytes(12),cipher=createCipheriv('aes-256-gcm',material,nonce);cipher.setAAD(aad(actor));
 const ciphertext=Buffer.concat([cipher.update(secret),cipher.final()]);
 return Object.freeze({version:1,key_id:keyId,nonce:nonce.toString('hex'),ciphertext:ciphertext.toString('hex'),tag:cipher.getAuthTag().toString('hex')});
 },
 open(actor,record){
 if(!id(actor)||!record||typeof record!=='object'||Array.isArray(record)||Object.keys(record).length!==5||!['version','key_id','nonce','ciphertext','tag'].every(k=>Object.hasOwn(record,k))||record.version!==1||record.key_id!==keyId||!hex(record.nonce,12)||!hex(record.tag,16)||typeof record.ciphertext!=='string'||record.ciphertext.length<40||record.ciphertext.length>128||record.ciphertext.length%2||!/^[a-f0-9]+$/.test(record.ciphertext))throw Error('Invalid MFA envelope');
 const cipher=createDecipheriv('aes-256-gcm',material,Buffer.from(record.nonce,'hex'));cipher.setAAD(aad(actor));cipher.setAuthTag(Buffer.from(record.tag,'hex'));
 return Buffer.concat([cipher.update(Buffer.from(record.ciphertext,'hex')),cipher.final()]);
 }
 });
}
