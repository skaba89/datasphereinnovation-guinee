import assert from 'node:assert/strict';import fs from 'node:fs';
const html=fs.readFileSync(new URL('../public-cms-articles/index.html',import.meta.url),'utf8'),js=fs.readFileSync(new URL('../public-cms-articles/editor.mjs',import.meta.url),'utf8');
assert.match(html,/noindex,nofollow/);assert.match(js,/prepareArticleFormExport/);assert.match(js,/entry.sections.length>=12/);assert.match(js,/entry.sections.length<=1/);assert.doesNotMatch(js,/\b(fetch|localStorage|sessionStorage)\s*[.(]/);assert.doesNotMatch(js,/innerHTML/);
