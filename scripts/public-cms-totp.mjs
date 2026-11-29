import {createHmac,timingSafeEqual} from 'node:crypto';
function code(secret,step){
 const buffer=Buffer.alloc(8);buffer.writeBigUInt64BE(BigInt(step));
 const mac=createHmac('sha1',secret).update(buffer).digest(),offset=mac[mac.length-1]&15;
 return String((mac.readUInt32BE(offset)&0x7fffffff)%1000000).padStart(6,'0');
}
export function createCmsTotpVerifier({clock=Date.now,maxActors=1000,reserveCounter=null}={}){
 if((reserveCounter!==null&&typeof reserveCounter!=='function')||typeof clock!=='function'||!Number.isSafeInteger(maxActors)||maxActors<1||maxActors>10000)throw Error('Invalid TOTP policy');
 const used=new Map();
 return Object.freeze({
 verify(actorId,secret,input){
 if(typeof actorId!=='string'||!/^[a-zA-Z0-9_-]{1,128}$/.test(actorId)||!Buffer.isBuffer(secret)||secret.length<20||secret.length>64||typeof input!=='string'||!/^\d{6}$/.test(input))return false;
 const t=clock();if(!Number.isSafeInteger(t)||t<0)return false;
 const step=Math.floor(t/30000);let matched=-1;
 for(const candidate of [step-1,step,step+1])if(candidate>=0&&timingSafeEqual(Buffer.from(code(secret,candidate)),Buffer.from(input)))matched=Math.max(matched,candidate);
 if(matched<0)return false;
 if(reserveCounter!==null)return reserveCounter(actorId,matched)===true;
 if(matched<=(used.get(actorId)??-1)||(!used.has(actorId)&&used.size>=maxActors))return false;
 used.set(actorId,matched);return true;
 }
 });
}
