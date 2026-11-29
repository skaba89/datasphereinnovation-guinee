import assert from 'node:assert/strict';
import {startPrivateCmsHttps} from './public-cms-loopback-https.mjs';
for(const origin of ['http://127.0.0.1:8443','https://0.0.0.0:8443','https://localhost:8443','https://127.0.0.1:8444','https://127.0.0.1:8443/path'])await assert.rejects(startPrivateCmsHttps({origin,port:8443}),/loopback/);
await assert.rejects(startPrivateCmsHttps({origin:'https://127.0.0.1:8443',port:8443}),/Distinct private keys/);
