// Local, append-only releases. A release is a directory on this machine: nothing is deployed.
import fs from 'node:fs';
import path from 'node:path';
import {createHash, randomUUID} from 'node:crypto';

const ACTIONS = new Set(['PUBLISH', 'ROLLBACK', 'WITHDRAW']);
const sha256 = data => createHash('sha256').update(data).digest('hex');
const escape = text => text.replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const directoryName = number => String(number).padStart(6, '0');

export function requirePrivateDirectory(directory) {
  const stat = fs.lstatSync(directory);
  if (!stat.isDirectory() || (stat.mode & 0o077) !== 0) throw Error(`Expected private directory: ${directory}`);
}

function syncDirectory(directory) {
  const fd = fs.openSync(directory, 'r');
  try { fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
}

function writeNew(file, data) {
  const fd = fs.openSync(file, 'wx', 0o600);
  try { fs.writeFileSync(fd, data); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
}

export function renderArticlePage(article, locale) {
  const content = article[locale];
  const sections = content.sections.map(([title, text]) => `<section><h2>${escape(title)}</h2><p>${escape(text)}</p></section>`);
  return `<!doctype html>
<html lang="${locale}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>${escape(content.title)}</title>
<meta name="description" content="${escape(content.description)}"></head>
<body><article><h1>${escape(content.title)}</h1><p>${escape(content.description)}</p>
${sections.join('\n')}
</article></body>
</html>
`;
}

export function createReleaseStore(root) {
  requirePrivateDirectory(root);
  const releasesRoot = path.join(root, 'releases');
  if (!fs.existsSync(releasesRoot)) fs.mkdirSync(releasesRoot, {mode: 0o700});
  requirePrivateDirectory(releasesRoot);

  function readManifest(number) {
    const manifest = JSON.parse(fs.readFileSync(path.join(releasesRoot, directoryName(number), 'manifest.json'), 'utf8'));
    if (manifest.schema_version !== 1 || manifest.number !== number || !ACTIONS.has(manifest.action) || manifest.deployed !== false) {
      throw Error(`Invalid release manifest: ${number}`);
    }
    return manifest;
  }

  function load() {
    for (const name of fs.readdirSync(releasesRoot)) {
      // Left by an interrupted write: never became a release.
      if (name.startsWith('.')) fs.rmSync(path.join(releasesRoot, name), {recursive: true, force: true});
    }
    const names = fs.readdirSync(releasesRoot).sort();
    return names.map((name, index) => {
      if (name !== directoryName(index + 1)) throw Error('Release history gap');
      return readManifest(index + 1);
    });
  }

  function pointCurrent(number) {
    const temporary = path.join(root, `.${randomUUID()}.tmp`);
    fs.symlinkSync(path.join('releases', directoryName(number)), temporary);
    fs.renameSync(temporary, path.join(root, 'current'));
    syncDirectory(root);
  }

  const manifests = load();
  if (manifests.length) pointCurrent(manifests.length);

  return Object.freeze({
    list: () => [...manifests],
    current: () => manifests.at(-1) ?? null,
    // `articles` is the complete new content: slug -> verified article.
    append({action, slug, draftId, actorId, approvedBy, reason, occurredAt, articles}) {
      if (!ACTIONS.has(action)) throw Error('Invalid release action');
      const number = manifests.length + 1;
      const files = {};
      for (const article of articles) {
        const {id, ...draft} = article;
        files[`articles/${article.slug}.json`] = JSON.stringify(draft, null, 2) + '\n';
        for (const locale of ['fr', 'en']) files[`pages/${article.slug}.${locale}.html`] = renderArticlePage(article, locale);
      }
      const manifest = {
        schema_version: 1, number, action, slug, draft_id: draftId, actor_id: actorId, approved_by: approvedBy, reason,
        occurred_at: occurredAt, articles: Object.fromEntries(articles.map(a => [a.slug, a.id])),
        files: Object.fromEntries(Object.entries(files).map(([name, data]) => [name, sha256(data)])), deployed: false,
      };
      const temporary = path.join(releasesRoot, `.${randomUUID()}.tmp`);
      try {
        for (const directory of ['', 'articles', 'pages']) fs.mkdirSync(path.join(temporary, directory), {mode: 0o700});
        for (const [name, data] of Object.entries(files)) writeNew(path.join(temporary, name), data);
        writeNew(path.join(temporary, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
        for (const directory of ['articles', 'pages', '']) syncDirectory(path.join(temporary, directory));
        fs.renameSync(temporary, path.join(releasesRoot, directoryName(number)));
      } finally {
        fs.rmSync(temporary, {recursive: true, force: true});
      }
      syncDirectory(releasesRoot);
      manifests.push(manifest);
      pointCurrent(number);
      return manifest;
    },
    verifyFiles() {
      for (const manifest of manifests) {
        const directory = path.join(releasesRoot, directoryName(manifest.number));
        const found = fs.readdirSync(directory, {recursive: true, withFileTypes: true}).filter(entry => !entry.isDirectory());
        if (found.length !== Object.keys(manifest.files).length + 1) throw Error(`Unexpected file in release ${manifest.number}`);
        for (const [name, digest] of Object.entries(manifest.files)) {
          if (sha256(fs.readFileSync(path.join(directory, name))) !== digest) throw Error(`Altered release ${manifest.number}: ${name}`);
        }
      }
      return manifests.length;
    },
  });
}
