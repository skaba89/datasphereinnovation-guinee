import {randomBytes} from 'node:crypto';
const alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
export function encodeMfaBase32(buffer){
 if(!Buffer.isBuffer(buffer)||buffer.length<1||buffer.length>64)throw Error('Invalid base32 input');
 let bits=0,value=0,out='';
 for(const byte of buffer){value=(value<<8)|byte;bits+=8;while(bits>=5){bits-=5;out+=alphabet[(value>>>bits)&31];}}
 if(bits)out+=alphabet[(value<<(5-bits))&31];return out;
}
export function prepareMfaEnrollment(actor){
 if(typeof actor!=='string'||!/^[a-zA-Z0-9_-]{1,128}$/.test(actor))throw Error('Invalid actor');
 const secret=randomBytes(20),issuer='DSIG Studio',encoded=encodeMfaBase32(secret);
 const params=new URLSearchParams({secret:encoded,issuer,algorithm:'SHA1',digits:'6',period:'30'});
 return {secret,uri:'otpauth://totp/'+encodeURIComponent(issuer)+':'+encodeURIComponent(actor)+'?'+params.toString(),publication_authorized:false};
}
