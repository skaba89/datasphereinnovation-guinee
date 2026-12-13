// The real CMS, as an operator runs it: separate processes, real HTTPS, real accounts and MFA.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import https from 'node:https';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import {createHmac} from 'node:crypto';
import {execFileSync, spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';

const CLI = fileURLToPath(new URL('./cms-server.mjs', import.meta.url));
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'cms-journey-'));
const file = name => path.join(root, name);
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const output = []; // everything the CMS printed: must never contain a secret
const secrets = [];
const otpSecrets = {}, lastStep = {};
const passwords = {alice: 'phrase-de-test-alice', dave: 'phrase-de-test-dave', bob: 'phrase-de-test-bob', admin: 'phrase-de-test-admin', vera: 'phrase-de-test-vera'};
const roles = {alice: 'editor', dave: 'editor', bob: 'reviewer', admin: 'administrator', vera: 'viewer'};

function launch(args, {config = 'cms.json'} = {}) {
  const child = spawn(process.execPath, [CLI, ...args, '--config', file(config)], {stdio: ['pipe', 'pipe', 'pipe']});
  child.text = '';
  for (const stream of [child.stdout, child.stderr]) stream.on('data', data => { child.text += data; output.push(String(data)); });
  child.stdin.on('error', () => {});
  child.exited = new Promise(resolve => child.once('exit', (code, signal) => resolve(code ?? signal)));
  return child;
}
async function cli(args, {input, config, code = 0} = {}) {
  const child = launch(args, {config});
  child.stdin.end(input === undefined ? '' : `${input}\n`);
  assert.equal(await child.exited, code, `${args[0]} : ${child.text}`);
  return child.text;
}
function totp(user, step) {
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(step));
  const mac = createHmac('sha1', otpSecrets[user]).update(counter).digest();
  return String((mac.readUInt32BE(mac.at(-1) & 15) & 0x7fffffff) % 1e6).padStart(6, '0');
}
const step30 = () => Math.floor(Date.now() / 30000);
function base32(text) {
  let bits = '';
  for (const c of text) bits += 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(c).toString(2).padStart(5, '0');
  return Buffer.from(bits.match(/.{8}/g).map(byte => parseInt(byte, 2)));
}
async function enroll(user) {
  const secretFile = file(`${user}.uri`);
  const child = launch(['enroll-mfa', '--id', user, '--secret-file', secretFile]);
  for (let i = 0; !child.text.includes('Secret écrit') && i < 200; i++) await sleep(50);
  assert.equal(fs.statSync(secretFile).mode & 0o777, 0o600);
  const secret = new URL(fs.readFileSync(secretFile, 'utf8').trim()).searchParams.get('secret');
  secrets.push(secret);
  otpSecrets[user] = base32(secret);
  child.stdin.end(`${totp(user, step30())}\n`);
  assert.equal(await child.exited, 0, child.text);
  assert.equal(fs.existsSync(secretFile), false);
}

let port, cert, server;
const origin = () => `https://127.0.0.1:${port}`;
async function start(config = 'cms.json') {
  server = launch(['start'], {config});
  for (let i = 0; !server.text.includes('CMS privé prêt') && i < 400; i++) {
    if (server.exitCode !== null) throw Error(server.text);
    await sleep(50);
  }
  assert.match(server.text, /CMS privé prêt/);
}
function call(route, {method = 'GET', body, headers = {}} = {}) {
  return new Promise((resolve, reject) => {
    const data = body === undefined ? null : JSON.stringify(body);
    const request = https.request(origin() + route, {method, ca: cert, agent: false, headers: {...(data ? {'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(data), Origin: origin()} : {}), ...headers}}, response => {
      let raw = '';
      response.setEncoding('utf8');
      response.on('data', chunk => raw += chunk);
      response.on('end', () => resolve({status: response.statusCode, headers: response.headers, body: response.headers['content-type'].startsWith('application/json') ? JSON.parse(raw) : raw}));
    });
    request.on('error', reject);
    request.setTimeout(20000, () => request.destroy(Error('Timeout')));
    request.end(data ?? undefined);
  });
}
async function login(user) {
  // A code is accepted once: take the next unused one.
  let step = Math.max(step30(), (lastStep[user] ?? 0) + 1);
  while (step > step30() + 1) await sleep(500);
  lastStep[user] = step;
  const credentials = {id: user, password: passwords[user], otp: totp(user, step)};
  const result = await call('/api/cms/login', {method: 'POST', body: credentials});
  assert.equal(result.status, 200, `${user} : ${JSON.stringify(result.body)}`);
  assert.equal((await call('/api/cms/login', {method: 'POST', body: credentials})).status, 401, 'code replay');
  const session = {Cookie: result.headers['set-cookie'][0].split(';')[0], 'X-DSIG-CSRF': result.body.csrf};
  return {
    session,
    get: route => call(route, {headers: session}),
    post: (name, body, headers = {}) => call(`/api/cms/workflow/${name}`, {method: 'POST', body, headers: {...session, ...headers}}),
  };
}
const language = title => ({title, description: 'Description de test', sections: [['Section', 'Contenu de test']]});
const article = title => ({slug: 'article-parcours', fr: language(title), en: language(`${title} EN`)});
const ok = result => { assert.equal(result.status, 200, JSON.stringify(result.body)); assert.equal(result.body.publication_authorized, false); return result.body; };

try {
  const probe = net.createServer();
  await new Promise(resolve => probe.listen(0, '127.0.0.1', resolve));
  port = probe.address().port;
  await new Promise(resolve => probe.close(resolve));
  const certificate = (name, san, extra = []) => execFileSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=127.0.0.1', '-addext', `subjectAltName=${san}`, '-keyout', file(`${name}.key`), '-out', file(`${name}.crt`), ...extra], {stdio: 'ignore'});
  certificate('tls', 'IP:127.0.0.1');
  certificate('other', 'DNS:example.invalid');
  for (const name of ['tls.key', 'other.key']) fs.chmodSync(file(name), 0o600);
  cert = fs.readFileSync(file('tls.crt'));
  const config = {port, mfa_key_id: 'v1', state_dir: file('state'), output_dir: file('output'), tls_key_file: file('tls.key'), tls_cert_file: file('tls.crt'), mfa_key_file: file('mfa.key')};
  const writeConfig = (name, value) => fs.writeFileSync(file(name), JSON.stringify(value));
  writeConfig('cms.json', config);

  // Refuses an incomplete or dangerous configuration.
  const {mfa_key_file: _, ...incomplete} = config;
  const repository = path.dirname(path.dirname(CLI));
  for (const [value, message] of [[incomplete, /incomplète : mfa_key_file/], [{...config, debug: true}, /inconnus : debug/], [{...config, port: 80}, /port/],
    [{...config, output_dir: path.join(repository, 'dist')}, /hors du dépôt/], [{...config, output_dir: file('state/out')}, /séparés/], [{...config, mfa_key_file: file('state/mfa.key')}, /hors de state_dir/]]) {
    writeConfig('bad.json', value);
    assert.match(await cli(['init'], {config: 'bad.json', code: 1}), message);
  }
  fs.symlinkSync(repository, file('link'));
  writeConfig('bad.json', {...config, output_dir: file('link/dist/cms')});
  assert.match(await cli(['init'], {config: 'bad.json', code: 1}), /hors du dépôt/);
  assert.match(await cli(['start'], {code: 1}), /init/);

  // First accounts.
  await cli(['init']);
  assert.match(await cli(['init'], {code: 1}), /non vide/);
  assert.match(await cli(['start'], {code: 1}), /Aucun compte actif avec MFA/);
  assert.match(await cli(['add-account', '--id', 'alice', '--role', 'editor'], {input: 'court', code: 1}), /12 caractères/);
  for (const user of Object.keys(roles)) await cli(['add-account', '--id', user, '--role', roles[user]], {input: passwords[user]});
  assert.match(await cli(['add-account', '--id', 'Alice', '--role', 'reviewer'], {input: passwords.alice, code: 1}), /déjà présent/);
  assert.match(await cli(['enroll-mfa', '--id', 'alice'], {code: 1}), /--secret-file/);
  for (const user of Object.keys(roles)) await enroll(user);
  writeConfig('bad.json', {...config, tls_key_file: file('other.key'), tls_cert_file: file('other.crt')});
  assert.match(await cli(['start'], {config: 'bad.json', code: 1}), /127\.0\.0\.1/);

  await start();
  assert.match(await cli(['set-active', '--id', 'vera', '--active', 'no'], {code: 1}), /déjà utilisé/);
  const page = await call('/cms/articles');
  assert.equal(page.status, 200);
  assert.match(page.headers['content-security-policy'], /default-src 'none'/);
  assert.match((await call('/cms/login')).body, /href="\/cms\/articles"/);
  assert.equal((await call('/api/cms/workflow')).status, 403);
  assert.equal((await call('/api/cms/login', {method: 'POST', body: {id: 'alice', password: passwords.alice}})).status, 401, 'MFA required');

  const alice = await login('alice'), dave = await login('dave'), bob = await login('bob'), vera = await login('vera');
  let admin = await login('admin');

  // CSRF, origin, roles and unknown fields.
  const draft = {previous_id: null, article: article('Première version')};
  assert.equal((await alice.post('save', draft, {'X-DSIG-CSRF': bob.session['X-DSIG-CSRF']})).status, 403);
  assert.equal((await alice.post('save', draft, {Origin: 'https://example.invalid'})).status, 403);
  for (const user of [bob, admin, vera]) assert.equal((await user.post('save', draft)).status, 403);
  assert.equal((await alice.post('save', {...draft, actor: 'bob'})).status, 400);
  assert.equal((await alice.post('save', {previous_id: null, article: {...article('x'), slug: 'article-<b>'}})).status, 400);
  assert.equal((await call('/api/cms/articles', {method: 'POST', body: article('Contournement'), headers: alice.session})).status, 404, 'no untracked write');

  const v1 = ok(await alice.post('save', draft)).id;
  assert.equal((await call(`/api/cms/articles/${v1}`, {headers: vera.session})).body.fr.title, 'Première version');
  const conflict = await dave.post('save', {previous_id: null, article: article('Texte de Dave')});
  assert.equal(conflict.status, 409);
  assert.deepEqual([conflict.body.current_id, conflict.body.current_author], [v1, 'alice']);

  // Review by another person.
  ok(await alice.post('submit', {id: v1}));
  const approval = id => ({id, decision: 'APPROVED', comment: ''});
  for (const user of [alice, dave, admin]) assert.equal((await user.post('decide', approval(v1))).status, 403);
  assert.equal((await admin.post('publish', {id: v1, expected_release: 0})).status, 409);
  ok(await bob.post('decide', approval(v1)));
  for (const user of [alice, bob]) assert.equal((await user.post('publish', {id: v1, expected_release: 0})).status, 403);
  assert.equal(ok(await admin.post('publish', {id: v1, expected_release: 0})).deployed, false);
  const v2 = ok(await dave.post('save', {previous_id: v1, article: article('Deuxième version')})).id;
  assert.equal(ok(await dave.post('preview', {id: v2, locale: 'fr'})).title, 'Deuxième version');
  ok(await dave.post('submit', {id: v2}));
  ok(await bob.post('decide', approval(v2)));
  ok(await admin.post('publish', {id: v2, expected_release: 1}));
  const published = directory => fs.readFileSync(path.join(directory, 'current/pages/article-parcours.fr.html'), 'utf8');
  assert.match(published(config.output_dir), /Deuxième version/);

  // A killed server: the state is kept, the sessions are not.
  server.kill('SIGKILL');
  await server.exited;
  fs.writeFileSync(path.join(config.state_dir, 'mfa-replay/admin.lock'), '', {mode: 0o600});
  await start();
  assert.equal((await admin.get('/api/cms/workflow')).status, 403);
  admin = await login('admin');
  let state = ok(await admin.get('/api/cms/workflow'));
  assert.equal(state.current_release, 2);
  assert.deepEqual(state.articles[0].versions.map(v => [v.id, v.author, v.state]), [[v2, 'dave', 'APPROVED'], [v1, 'alice', 'APPROVED']]);

  ok(await admin.post('rollback', {id: v1, expected_release: 2, reason: 'Retour de test'}));
  assert.match(published(config.output_dir), /Première version/);
  const audit = ok(await admin.get('/api/cms/workflow/audit'));
  assert.deepEqual([audit.events[0].action, audit.events[0].actor], ['release.rolled_back', 'admin']);
  assert.equal(audit.total, 9);

  // Two writes at the same moment: only one wins.
  const aliceAgain = await login('alice'), daveAgain = await login('dave');
  const race = await Promise.all([aliceAgain.post('save', {previous_id: v2, article: article('Course A')}), daveAgain.post('save', {previous_id: v2, article: article('Course D')})]);
  assert.deepEqual(race.map(r => r.status).sort(), [200, 409]);

  // Clean stop, verification, then restoration of a copy elsewhere.
  server.kill('SIGTERM');
  assert.equal(await server.exited, 0);
  assert.match(await cli(['check']), /10 événements d’audit, 3 publications locales/);
  // Like the documented backup: permissions are part of the state.
  execFileSync('cp', ['-a', config.state_dir, file('restored-state')]);
  execFileSync('cp', ['-a', config.output_dir, file('restored-output')]);
  writeConfig('restored.json', {...config, state_dir: file('restored-state'), output_dir: file('restored-output')});
  assert.match(await cli(['check'], {config: 'restored.json'}), /10 événements d’audit, 3 publications locales/);

  // Account removal takes effect; altered evidence is refused.
  await cli(['set-active', '--id', 'vera', '--active', 'no']);
  await cli(['reset-mfa', '--id', 'bob']);
  assert.match(await cli(['check']), /rôles sans compte prêt : reviewer/);
  await start();
  assert.equal((await call('/api/cms/login', {method: 'POST', body: {id: 'vera', password: passwords.vera, otp: totp('vera', step30() + 1)}})).status, 401);
  server.kill('SIGTERM');
  await server.exited;
  fs.appendFileSync(path.join(config.output_dir, 'releases/000001/articles/article-parcours.json'), ' ');
  assert.match(await cli(['check'], {code: 1}), /Altered release 1/);

  const printed = output.join('');
  for (const secret of [...secrets, ...Object.values(passwords), fs.readFileSync(config.mfa_key_file, 'utf8').trim()]) assert.equal(printed.includes(secret), false, 'secret printed');
} finally {
  if (server && server.exitCode === null && server.signalCode === null) { server.kill('SIGKILL'); await server.exited; }
  fs.rmSync(root, {recursive: true, force: true});
}
console.log('CMS operational journey PASS');
