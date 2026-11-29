import assert from 'node:assert/strict';
import {encodeMfaBase32,prepareMfaEnrollment} from './public-cms-mfa-enrollment.mjs';
assert.equal(encodeMfaBase32(Buffer.from('foobar')),'MZXW6YTBOI');
const a=prepareMfaEnrollment('alice'),b=prepareMfaEnrollment('alice'),u=new URL(a.uri);
assert.equal(a.secret.length,20);assert.notDeepEqual(a.secret,b.secret);
assert.equal(u.protocol,'otpauth:');assert.equal(u.hostname,'totp');assert.equal(decodeURIComponent(u.pathname),'/DSIG Studio:alice');
assert.equal(u.searchParams.get('secret'),encodeMfaBase32(a.secret));assert.equal(u.searchParams.get('period'),'30');assert.equal(u.searchParams.get('digits'),'6');
assert.throws(()=>prepareMfaEnrollment('../escape'));assert.equal(a.publication_authorized,false);
