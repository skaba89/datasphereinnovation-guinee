import {randomBytes,scrypt,timingSafeEqual} from 'node:crypto';
import {promisify} from 'node:util';
const derive=promisify(scrypt);
const options=Object.freeze({N:131072,r:8,p:1,maxmem:192*1024*1024});
const valid=p=>typeof p==='string'&&Buffer.byteLength(p,'utf8')>=12&&Buffer.byteLength(p,'utf8')<=1024;
let busy=0;
async function key(password,salt){
 if(busy>=2)throw Error('Password verifier busy');
 busy++;try{return await derive(password,salt,32,options);}finally{busy--;}
}
export async function hashCmsPassword(password){
 if(!valid(password))throw Error('Invalid password length');
 const salt=randomBytes(32),hash=await key(password,salt);
 return 'scrypt-v1$'+salt.toString('hex')+'$'+hash.toString('hex');
}
export async function verifyCmsPassword(password,record){
 if(!valid(password)||typeof record!=='string'||!/^scrypt-v1\$[a-f0-9]{64}\$[a-f0-9]{64}$/.test(record))return false;
 const [,salt,hash]=record.split('$');
 return timingSafeEqual(await key(password,Buffer.from(salt,'hex')),Buffer.from(hash,'hex'));
}
