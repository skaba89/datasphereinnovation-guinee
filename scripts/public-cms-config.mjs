// Operator configuration of the private CMS. Every field is mandatory: there is no default value.
import fs from 'node:fs';
import path from 'node:path';
import {X509Certificate, createPrivateKey} from 'node:crypto';
import {fileURLToPath} from 'node:url';

const REPOSITORY = fs.realpathSync(fileURLToPath(new URL('..', import.meta.url)));
const PATHS = ['state_dir', 'output_dir', 'tls_key_file', 'tls_cert_file', 'mfa_key_file'];
const FIELDS = ['port', 'mfa_key_id', ...PATHS];
const inside = (child, parent) => child === parent || child.startsWith(parent + path.sep);

// Resolve links of the part that exists, so that a link cannot hide a forbidden location.
function realLocation(file) {
  if (fs.existsSync(file)) return fs.realpathSync(file);
  const parent = path.dirname(file);
  return parent === file ? file : path.join(realLocation(parent), path.basename(file));
}

export function readCmsConfig(file) {
  let input;
  try { input = JSON.parse(fs.readFileSync(file, 'utf8')); } catch { throw Error(`Configuration illisible : ${file}`); }
  if (!input || typeof input !== 'object' || Array.isArray(input)) throw Error('Configuration invalide');
  const missing = FIELDS.filter(key => !Object.hasOwn(input, key));
  const unknown = Object.keys(input).filter(key => !FIELDS.includes(key));
  if (missing.length) throw Error(`Configuration incomplète : ${missing.join(', ')}`);
  if (unknown.length) throw Error(`Champs inconnus : ${unknown.join(', ')}`);
  if (!Number.isSafeInteger(input.port) || input.port < 1024 || input.port > 65535) throw Error('port : entier de 1024 à 65535 attendu');
  if (typeof input.mfa_key_id !== 'string' || !/^[a-zA-Z0-9_-]{1,128}$/.test(input.mfa_key_id)) throw Error('mfa_key_id invalide');
  for (const key of PATHS) {
    if (typeof input[key] !== 'string' || !path.isAbsolute(input[key])) throw Error(`${key} : chemin absolu attendu`);
    input[key] = realLocation(path.normalize(input[key]));
    if (key !== 'tls_cert_file' && inside(input[key], REPOSITORY)) throw Error(`${key} doit être hors du dépôt`);
  }
  if (inside(input.state_dir, input.output_dir) || inside(input.output_dir, input.state_dir)) throw Error('state_dir et output_dir doivent être séparés');
  if (inside(REPOSITORY, input.output_dir) || inside(REPOSITORY, input.state_dir)) throw Error('Le dépôt ne doit pas être dans state_dir ou output_dir');
  if (inside(input.mfa_key_file, input.state_dir) || inside(input.mfa_key_file, input.output_dir)) throw Error('mfa_key_file doit être hors de state_dir et output_dir');
  const state = name => path.join(input.state_dir, name);
  return Object.freeze({
    ...input,
    origin: `https://127.0.0.1:${input.port}`,
    accountFile: state('accounts.json'), checkpointFile: state('audit-checkpoint.json'), lockFile: state('.lock'),
    directories: Object.freeze({
      registryRoot: state('mfa'), replayRoot: state('mfa-replay'), articleRoot: state('articles'),
      reviewRoot: state('reviews'), noteRoot: state('review-notes'), auditRoot: state('audit'),
    }),
  });
}

function readPrivate(file, label) {
  const fd = fs.openSync(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
  try {
    const stat = fs.fstatSync(fd);
    if (!stat.isFile() || (stat.mode & 0o077) !== 0 || stat.size > 65536) throw Error(`${label} : fichier privé (mode 600) attendu`);
    return fs.readFileSync(fd);
  } finally {
    fs.closeSync(fd);
  }
}

export function readMfaKey(config) {
  const text = readPrivate(config.mfa_key_file, 'mfa_key_file').toString('utf8').trim();
  if (!/^[a-f0-9]{64}$/.test(text)) throw Error('mfa_key_file : 64 caractères hexadécimaux attendus');
  return Buffer.from(text, 'hex');
}

export function readTls(config, now = new Date()) {
  const key = readPrivate(config.tls_key_file, 'tls_key_file');
  const cert = fs.readFileSync(config.tls_cert_file);
  const certificate = new X509Certificate(cert);
  if (!certificate.checkPrivateKey(createPrivateKey(key))) throw Error('Le certificat et la clé TLS ne correspondent pas');
  if (!certificate.checkIP('127.0.0.1')) throw Error('Le certificat TLS doit couvrir l’adresse IP 127.0.0.1');
  if (now < new Date(certificate.validFrom) || now > new Date(certificate.validTo)) throw Error('Certificat TLS expiré ou pas encore valide');
  return {key, cert};
}

// One process at a time on a state directory. A lock left by a dead process is taken over.
export function lockState(config) {
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      fs.writeFileSync(config.lockFile, `${process.pid}\n`, {flag: 'wx', mode: 0o600});
      return () => fs.rmSync(config.lockFile, {force: true});
    } catch (error) {
      if (error.code === 'ENOENT') throw Error('État absent : lancez d’abord la commande init');
      if (error.code !== 'EEXIST') throw error;
    }
    const owner = Number(fs.readFileSync(config.lockFile, 'utf8'));
    if (Number.isSafeInteger(owner) && owner > 0 && owner !== process.pid) {
      let alive = true;
      try { process.kill(owner, 0); } catch (error) { alive = error.code !== 'ESRCH'; }
      if (alive) throw Error(`État déjà utilisé par le processus ${owner}. Arrêtez le CMS avant cette commande.`);
    }
    fs.rmSync(config.lockFile, {force: true});
  }
  throw Error('Verrou indisponible');
}
