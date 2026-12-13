#!/usr/bin/env node
// Private CMS: start it and manage its accounts. Guide: docs/CMS_OPERATIONS.md
import fs from 'node:fs';
import path from 'node:path';
import {randomBytes} from 'node:crypto';
import {parseArgs} from 'node:util';
import {lockState, readCmsConfig, readMfaKey, readTls} from './public-cms-config.mjs';
import {cmsPermissions} from './public-cms-permissions.mjs';
import {hashCmsPassword} from './public-cms-password.mjs';
import {createCmsAccountRegistry, readCmsAccountRegistry} from './public-cms-account-registry.mjs';
import {createMfaEnvelope} from './public-cms-mfa-envelope.mjs';
import {createMfaRegistry} from './public-cms-mfa-registry.mjs';
import {createConfirmedMfaEnrollment} from './public-cms-confirmed-enrollment.mjs';
import {createCmsWorkflow, writePrivateFile} from './public-cms-workflow.mjs';
import {startPrivateCmsHttps} from './public-cms-loopback-https.mjs';

const ROLES = ['viewer', 'editor', 'reviewer', 'administrator'];
const USAGE = `Usage : node scripts/cms-server.mjs COMMANDE --config FICHIER [options]
  init                                   crée l’état privé et la clé MFA
  add-account --id ID --role ROLE        rôles : ${ROLES.join(', ')}
  set-password --id ID
  set-active --id ID --active yes|no
  enroll-mfa --id ID [--secret-file F]   confirmé par un code de l’application d’authentification
  reset-mfa --id ID
  check                                  vérifie les comptes, l’audit, les articles et les publications locales
  start`;

// --- operator input: never an argument, never echoed ---
let pipedLines;
async function ask(label, {hidden = false} = {}) {
  if (!process.stdin.isTTY) {
    if (!pipedLines) {
      const {createInterface} = await import('node:readline');
      pipedLines = createInterface({input: process.stdin})[Symbol.asyncIterator]();
    }
    const {value, done} = await pipedLines.next();
    if (done) throw Error('Saisie interrompue');
    return value;
  }
  process.stderr.write(`${label} : `);
  return new Promise((resolve, reject) => {
    let text = '';
    const input = process.stdin;
    input.setRawMode(true);
    input.setEncoding('utf8');
    input.resume();
    const finish = action => {
      input.setRawMode(false);
      input.pause();
      input.removeListener('data', read);
      process.stderr.write('\n');
      action();
    };
    function read(chunk) {
      for (const character of chunk) {
        if (character === '\r' || character === '\n') return finish(() => resolve(text));
        if (character === '\u0003') return finish(() => reject(Error('Saisie interrompue')));
        if (character === '\u007f' || character === '\b') text = text.slice(0, -1);
        else if (character >= ' ') text += character;
        if (!hidden && character >= ' ' && character !== '\u007f') process.stderr.write(character);
      }
    }
    input.on('data', read);
  });
}

async function askPassword() {
  const password = await ask('Mot de passe (12 caractères au moins)', {hidden: true});
  if (process.stdin.isTTY && password !== await ask('Confirmer le mot de passe', {hidden: true})) throw Error('Les mots de passe diffèrent');
  if (Buffer.byteLength(password) < 12) throw Error('Mot de passe : 12 caractères au moins');
  return hashCmsPassword(password);
}

// --- accounts ---
const readAccounts = config => {
  readCmsAccountRegistry(config.accountFile);
  return JSON.parse(fs.readFileSync(config.accountFile, 'utf8'));
};
const writeAccounts = (config, records) => {
  createCmsAccountRegistry(records);
  writePrivateFile(config.accountFile, JSON.stringify(records, null, 2) + '\n');
};
function requireAccount(records, id) {
  const account = records.find(record => record.id === id);
  if (!account) throw Error(`Compte inconnu : ${id}`);
  return account;
}
const mfaRegistry = config => createMfaRegistry(config.directories.registryRoot, createMfaEnvelope(readMfaKey(config), config.mfa_key_id));
function hasMfa(registry, id) {
  const secret = registry.lookup(id);
  secret?.fill(0);
  return secret !== null;
}

const workflowOf = config => createCmsWorkflow({...config.directories, checkpointFile: config.checkpointFile, outputRoot: config.output_dir});

// --- commands ---
function init(config) {
  for (const target of [config.state_dir, config.output_dir]) {
    if (fs.existsSync(target) && fs.readdirSync(target).length) throw Error(`Répertoire non vide : ${target}`);
  }
  if (fs.existsSync(config.mfa_key_file)) throw Error(`Clé MFA déjà présente : ${config.mfa_key_file}`);
  for (const directory of [config.state_dir, config.output_dir, ...Object.values(config.directories)]) {
    fs.mkdirSync(directory, {recursive: true, mode: 0o700});
    fs.chmodSync(directory, 0o700);
  }
  fs.writeFileSync(config.mfa_key_file, randomBytes(32).toString('hex') + '\n', {flag: 'wx', mode: 0o600});
  writePrivateFile(config.checkpointFile, JSON.stringify({schema_version: 1, event_count: 0, head: null}) + '\n');
  writeAccounts(config, []);
  console.log('État créé. Conservez la clé MFA séparément de la sauvegarde de l’état.');
}

async function addAccount(config, {id, role}) {
  if (!/^[a-zA-Z0-9_-]{1,128}$/.test(id ?? '')) throw Error('--id : lettres, chiffres, tiret ou souligné');
  if (!cmsPermissions(role).length) throw Error(`--role attendu : ${ROLES.join(', ')}`);
  const records = readAccounts(config);
  // Login attempts and file names ignore case on some systems: refuse look-alikes.
  if (records.some(record => record.id.toLowerCase() === id.toLowerCase())) throw Error(`Compte déjà présent : ${id}`);
  writeAccounts(config, [...records, {id, role, active: true, password_hash: await askPassword()}]);
  console.log(`Compte ${id} (${role}) créé. Enregistrez maintenant sa MFA : enroll-mfa --id ${id}`);
}

async function setPassword(config, {id}) {
  const records = readAccounts(config);
  requireAccount(records, id).password_hash = await askPassword();
  writeAccounts(config, records);
  console.log(`Mot de passe de ${id} remplacé.`);
}

function setActive(config, {id, active}) {
  if (!['yes', 'no'].includes(active)) throw Error('--active yes ou no attendu');
  const records = readAccounts(config);
  requireAccount(records, id).active = active === 'yes';
  writeAccounts(config, records);
  console.log(`Compte ${id} ${active === 'yes' ? 'activé' : 'désactivé'}.`);
}

async function enrollMfa(config, {id, 'secret-file': secretFile}) {
  requireAccount(readAccounts(config), id);
  if (!secretFile && !process.stderr.isTTY) throw Error('Sans terminal, indiquez --secret-file : le secret n’est jamais écrit dans un journal');
  const enrollment = createConfirmedMfaEnrollment({registry: mfaRegistry(config)});
  const {challenge, uri} = enrollment.begin(id);
  try {
    if (secretFile) {
      fs.writeFileSync(secretFile, uri + '\n', {flag: 'wx', mode: 0o600});
      console.log('Secret écrit dans le fichier demandé. Il sera effacé après la confirmation.');
    } else {
      process.stderr.write(`À saisir dans l’application d’authentification, puis à effacer de l’écran :\n${uri}\n`);
    }
    for (let attempt = 0; attempt < 3; attempt++) {
      if (enrollment.confirm(id, challenge, (await ask('Code à 6 chiffres')).trim())) {
        console.log(`MFA de ${id} enregistrée.`);
        return;
      }
      console.error('Code refusé.');
    }
    throw Error('MFA non enregistrée : recommencez');
  } finally {
    if (secretFile) fs.rmSync(secretFile, {force: true});
  }
}

function resetMfa(config, {id}) {
  requireAccount(readAccounts(config), id);
  fs.rmSync(path.join(config.directories.registryRoot, `${id}.json`), {force: true});
  console.log(`MFA de ${id} supprimée : connexion impossible jusqu’à enroll-mfa.`);
}

function accountReadiness(config) {
  const registry = mfaRegistry(config);
  const ready = readAccounts(config).filter(account => account.active && hasMfa(registry, account.id));
  if (!ready.length) throw Error('Aucun compte actif avec MFA : utilisez add-account puis enroll-mfa');
  return ['editor', 'reviewer', 'administrator'].filter(role => !ready.some(account => account.role === role));
}

function check(config) {
  readTls(config);
  const missingRoles = accountReadiness(config);
  const {events, releases} = workflowOf(config).verify();
  console.log(`Vérification réussie : ${events} événements d’audit, ${releases} publications locales.`);
  if (missingRoles.length) console.log(`Cycle incomplet, rôles sans compte prêt : ${missingRoles.join(', ')}`);
}

async function start(config, release) {
  const tls = readTls(config);
  const missingRoles = accountReadiness(config);
  const {directories} = config;
  // A reservation interrupted by a crash would block its account for ever. The state lock makes this safe.
  for (const name of fs.readdirSync(directories.replayRoot)) if (name.endsWith('.lock')) fs.rmSync(path.join(directories.replayRoot, name));
  const server = await startPrivateCmsHttps({
    tls, port: config.port, origin: config.origin, enableLoginUi: true, accountFile: config.accountFile,
    registryRoot: directories.registryRoot, replayRoot: directories.replayRoot, articleRoot: directories.articleRoot,
    mfaKey: readMfaKey(config), keyId: config.mfa_key_id, csrfKey: randomBytes(32), workflow: workflowOf(config),
  });
  console.log(`CMS privé prêt : ${config.origin}/cms/login`);
  if (missingRoles.length) console.log(`Cycle incomplet, rôles sans compte prêt : ${missingRoles.join(', ')}`);
  const stop = () => {
    server.close(() => { release(); process.exit(0); });
    server.closeAllConnections();
  };
  process.once('SIGINT', stop);
  process.once('SIGTERM', stop);
}

const COMMANDS = {
  'add-account': [addAccount, ['id', 'role']], 'set-password': [setPassword, ['id']], 'set-active': [setActive, ['id', 'active']],
  'enroll-mfa': [enrollMfa, ['id', 'secret-file']], 'reset-mfa': [resetMfa, ['id']], check: [check, []],
};

async function main() {
  process.umask(0o077);
  const options = Object.fromEntries(['config', 'id', 'role', 'active', 'secret-file'].map(name => [name, {type: 'string'}]));
  const {values, positionals} = parseArgs({options, allowPositionals: true});
  const [command] = positionals;
  if (positionals.length !== 1 || !values.config || !(command === 'init' || command === 'start' || Object.hasOwn(COMMANDS, command))) throw Error(USAGE);
  const config = readCmsConfig(values.config);
  const {config: _, ...given} = values;
  const unexpected = Object.keys(given).filter(name => !(COMMANDS[command]?.[1] ?? []).includes(name));
  if (unexpected.length) throw Error(`Option inattendue pour ${command} : --${unexpected.join(', --')}`);
  if (command === 'init') return init(config);
  const release = lockState(config);
  if (command === 'start') {
    try { await start(config, release); } catch (error) { release(); throw error; }
    return;
  }
  try { await COMMANDS[command][0](config, given); } finally { release(); }
  process.stdin.destroy();
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
  process.stdin.destroy();
});
