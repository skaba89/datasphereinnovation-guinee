import assert from 'node:assert/strict';import fs from 'node:fs';
const html=fs.readFileSync(new URL('../public-cms-login/index.html',import.meta.url),'utf8'),js=fs.readFileSync(new URL('../public-cms-login/login.mjs',import.meta.url),'utf8');
assert.match(html,/noindex,nofollow/);assert.match(html,/type="password" autocomplete="current-password"/);assert.match(html,/type="submit" disabled/);assert.match(js,/preventDefault/);assert.doesNotMatch(js,/\b(fetch|localStorage|sessionStorage)\s*[.(]/);
