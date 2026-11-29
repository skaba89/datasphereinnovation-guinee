import {createHash} from 'node:crypto';
export function createCmsLoginThrottle({clock=Date.now,windowMs=900000,perIdentity=5,perSource=30,maxKeys=10000}={}){
 if(typeof clock!=='function'||![windowMs,perIdentity,perSource,maxKeys].every(Number.isSafeInteger)||windowMs<1||windowMs>86400000||perIdentity<1||perSource<1||maxKeys<2||maxKeys>100000)throw Error('Invalid throttle policy');
 const keys=new Map();let last=0;
 const digest=(prefix,value)=>prefix+createHash('sha256').update(value).digest('hex');
 return Object.freeze({
 // Source must be derived from trusted server connection metadata, never untrusted forwarded headers.
 reserve(identity,source){
 if(typeof identity!=='string'||identity.length<1||identity.length>128||typeof source!=='string'||source.length<1||source.length>256)return false;
 const t=clock();if(!Number.isSafeInteger(t)||t<last)return false;last=t;
 for(const [k,v] of keys)if(t>=v.end)keys.delete(k);
 const ids=[digest('i:',identity.toLowerCase()),digest('s:',source)],limits=[perIdentity,perSource];
 if(ids.some((k,i)=>(keys.get(k)?.count??0)>=limits[i])||keys.size+ids.filter(k=>!keys.has(k)).length>maxKeys)return false;
 for(const k of ids){const v=keys.get(k)??{count:0,end:t+windowMs};v.count++;keys.set(k,v);}
 return true;
 }
 });
}
