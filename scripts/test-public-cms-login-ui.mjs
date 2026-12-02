import assert from 'node:assert/strict';import fs from 'node:fs';
const html=fs.readFileSync(new URL('../public-cms-login/index.html',import.meta.url),'utf8'),js=fs.readFileSync(new URL('../public-cms-login/login.mjs',import.meta.url),'utf8');
assert.match(html,/noindex,nofollow/);assert.match(html,/type="password" autocomplete="current-password"/);assert.match(html,/type="submit" disabled/);assert.match(js,/preventDefault/);assert.doesNotMatch(js,/\b(localStorage|sessionStorage)\s*[.(]/);

assert.match(html,/autocomplete="one-time-code"/);assert.doesNotMatch(html,/name="dsig-private-mfa"/);assert.match(js,/location\.protocol==='https:'/);assert.match(js,/location\.hostname==='127\.0\.0\.1'/);assert.match(js,/dsig-private-mfa/);assert.match(js,/credentials:'same-origin'/);
const formHtml=html.slice(html.indexOf('<form id="login"'),html.indexOf('</form>'));assert.match(formHtml.slice(formHtml.indexOf('<button')),/^<button type="submit" disabled>/);assert.equal((formHtml.match(/<button\b/g)||[]).length,1);
assert.match(js,/function conceal\(\)\{reveal\.checked=false;password\.type='password';/);assert.match(js,/const payload=\{id:identity\.value,password:password\.value,otp:otp\.value\};clearSecrets\(\);/);assert.doesNotMatch(js,/innerHTML|console\./);
