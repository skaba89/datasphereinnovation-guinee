import {randomBytes,createHmac,timingSafeEqual} from 'node:crypto';
const id=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,128}$/.test(v);
const code=v=>typeof v==='string'&&/^[a-f0-9]{32}$/.test(v);
const hash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
export function createMfaRecoveryCodes(key){
 if(!Buffer.isBuffer(key)||key.length!==32)throw Error('Invalid recovery key');
 const secret=Buffer.from(key);
 const digest=(actor,value)=>createHmac('sha256',secret).update(JSON.stringify(['dsig-recovery-v1',actor,value])).digest('hex');
 return Object.freeze({
 generate(actor,count=8){
 if(!id(actor)||!Number.isSafeInteger(count)||count<1||count>16)throw Error('Invalid recovery policy');
 const codes=Array.from({length:count},()=>randomBytes(16).toString('hex'));
 return {codes,hashes:codes.map(value=>digest(actor,value))};
 },
 consume(actor,value,hashes){
 if(!id(actor)||!code(value)||!Array.isArray(hashes)||hashes.length>16||!hashes.every(hash)||new Set(hashes).size!==hashes.length)return null;
 const candidate=Buffer.from(digest(actor,value),'hex');let index=-1;
 for(let i=0;i<hashes.length;i++)if(timingSafeEqual(candidate,Buffer.from(hashes[i],'hex')))index=i;
 if(index<0)return null;
 return Object.freeze(hashes.filter((_,i)=>i!==index));
 }
 });
}
