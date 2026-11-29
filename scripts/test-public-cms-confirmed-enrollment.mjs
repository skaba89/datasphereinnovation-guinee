import assert from 'node:assert/strict';
import {createHmac} from 'node:crypto';
import {createConfirmedMfaEnrollment} from './public-cms-confirmed-enrollment.mjs';
let time=59000;const records=new Map(),registry={lookup:id=>records.has(id)?Buffer.from(records.get(id)):null,enroll(id,secret){if(records.has(id))throw Error('exists');records.set(id,Buffer.from(secret));}};
const service=createConfirmedMfaEnrollment({registry,clock:()=>time});
function otp(uri){const s=new URL(uri).searchParams.get('secret');let v=0,bits=0,out=[];for(const c of s){v=(v<<5)|'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(c);bits+=5;if(bits>=8){bits-=8;out.push((v>>>bits)&255);}}const counter=Buffer.alloc(8);counter.writeBigUInt64BE(BigInt(Math.floor(time/30000)));const h=createHmac('sha1',Buffer.from(out)).update(counter).digest();return String((h.readUInt32BE(h.at(-1)&15)&0x7fffffff)%1000000).padStart(6,'0');}
const a=service.begin('alice');assert.equal(records.size,0);assert.equal(service.confirm('bob',a.challenge,otp(a.uri)),false);
assert.equal(service.confirm('alice',a.challenge,otp(a.uri)),true);assert.equal(records.size,1);assert.equal(service.confirm('alice',a.challenge,otp(a.uri)),false);assert.throws(()=>service.begin('alice'));
const b=service.begin('bob');time+=300000;assert.equal(service.confirm('bob',b.challenge,otp(b.uri)),false);assert.equal(records.size,1);
