import assert from 'node:assert/strict';
import {createCmsLoginThrottle} from './public-cms-login-throttle.mjs';
let t=0;const s=createCmsLoginThrottle({clock:()=>t,windowMs:100,perIdentity:2,perSource:3,maxKeys:8});
assert.equal(s.reserve('alice','ip1'),true);assert.equal(s.reserve('ALICE','ip2'),true);assert.equal(s.reserve('alice','ip3'),false);
assert.equal(s.reserve('bob','ip1'),true);assert.equal(s.reserve('carol','ip1'),true);assert.equal(s.reserve('dave','ip1'),false);
t=100;assert.equal(s.reserve('alice','ip1'),true);t=99;assert.equal(s.reserve('bob','ip1'),false);
const bounded=createCmsLoginThrottle({maxKeys:2});assert.equal(bounded.reserve('a','x'),true);assert.equal(bounded.reserve('b','x'),false);
assert.equal(bounded.reserve('','x'),false);
console.log('CMS login throttle PASS');
