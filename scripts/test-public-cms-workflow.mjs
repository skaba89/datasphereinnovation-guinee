import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createCmsWorkflow} from './public-cms-workflow.mjs';

const root = fs.mkdtempSync(path.join(os.tmpdir(), 'cms-workflow-'));
const dir = name => path.join(root, name);
const alice = {id: 'alice', role: 'editor'}, zoe = {id: 'zoe', role: 'editor'}, bob = {id: 'bob', role: 'reviewer'}, root_ = {id: 'admin', role: 'administrator'};
const text = (title, content = 'Contenu & détails "cités"') => ({title, description: 'Description', sections: [['Section', content]]});
const input = (title, slug = 'article-essai') => ({slug, fr: text(title), en: text(`${title} EN`)});
const status = expected => error => { assert.equal(error.status, expected, error.stack); return true; };
try {
  const roots = {articleRoot: dir('articles'), reviewRoot: dir('reviews'), noteRoot: dir('notes'), auditRoot: dir('audit')};
  for (const directory of [...Object.values(roots), dir('output')]) fs.mkdirSync(directory, {mode: 0o700});
  const checkpointFile = dir('checkpoint.json');
  fs.writeFileSync(checkpointFile, JSON.stringify({schema_version: 1, event_count: 0, head: null}), {mode: 0o600});
  const open = () => createCmsWorkflow({...roots, checkpointFile, outputRoot: dir('output')});
  let cms = open();

  // Drafts: roles, readable refusal, version conflict.
  assert.throws(() => cms.save(bob, {previous_id: null, article: input('V1')}), /permission/);
  assert.throws(() => cms.save(alice, {previous_id: null, article: {...input('V1'), slug: 'Mauvais'}}), status(400));
  const v1 = cms.save(alice, {previous_id: null, article: input('V1')}).id;
  assert.throws(() => cms.save(zoe, {previous_id: null, article: input('V2')}), error => error.status === 409 && error.details.current_id === v1 && error.details.current_author === 'alice');
  assert.equal(cms.save(alice, {previous_id: v1, article: input('V1')}).unchanged, true);
  assert.equal(cms.preview(alice, {id: v1, locale: 'en'}).title, 'V1 EN');

  // Review: an author never decides, even after a change of role; changes need a reason.
  assert.throws(() => cms.decide(bob, {id: v1, decision: 'APPROVED', comment: ''}), status(409));
  cms.submit(zoe, {id: v1});
  assert.throws(() => cms.submit(alice, {id: v1}), status(409));
  for (const id of ['alice', 'zoe']) assert.throws(() => cms.decide({id, role: 'reviewer'}, {id: v1, decision: 'APPROVED', comment: ''}), status(403));
  assert.throws(() => cms.decide(bob, {id: v1, decision: 'CHANGES_REQUESTED', comment: ' '}), status(400));
  cms.decide(bob, {id: v1, decision: 'CHANGES_REQUESTED', comment: 'Préciser la source'});
  assert.throws(() => cms.publish(root_, {id: v1, expected_release: 0}), status(409));
  const v2 = cms.save(alice, {previous_id: v1, article: input('V2')}).id;
  assert.throws(() => cms.submit(alice, {id: v1}), status(409));
  cms.submit(alice, {id: v2});
  cms.decide(bob, {id: v2, decision: 'APPROVED', comment: ''});

  // Local releases.
  for (const actor of [alice, bob]) assert.throws(() => cms.publish(actor, {id: v2, expected_release: 0}), /permission/);
  assert.deepEqual(cms.publish(root_, {id: v2, expected_release: 0}), {release: 1, action: 'PUBLISH', slug: 'article-essai', draft_id: v2, deployed: false});
  assert.throws(() => cms.publish(root_, {id: v2, expected_release: 1}), status(409));
  const page = () => fs.readFileSync(dir('output/current/pages/article-essai.fr.html'), 'utf8');
  assert.match(page(), /<h1>V2<\/h1>/);
  assert.match(page(), /Contenu &#38; détails &#34;cités&#34;/);
  const v3 = cms.save(alice, {previous_id: v2, article: input('V3')}).id;
  cms.submit(alice, {id: v3});
  cms.decide(bob, {id: v3, decision: 'APPROVED', comment: ''});
  assert.throws(() => cms.publish(root_, {id: v3, expected_release: 0}), status(409));
  assert.throws(() => cms.rollback(root_, {id: v3, expected_release: 1, reason: 'x'}), status(409));
  cms.publish(root_, {id: v3, expected_release: 1});
  assert.match(page(), /<h1>V3<\/h1>/);
  assert.throws(() => cms.rollback(root_, {id: v2, expected_release: 2, reason: ''}), status(400));
  cms.rollback(root_, {id: v2, expected_release: 2, reason: 'Erreur dans V3'});
  assert.match(page(), /<h1>V2<\/h1>/);
  cms.withdraw(root_, {id: v2, expected_release: 3, reason: 'Retrait'});
  assert.equal(fs.existsSync(dir('output/current/pages/article-essai.fr.html')), false);
  assert.equal(fs.existsSync(dir('output/releases/000002/pages/article-essai.fr.html')), true);
  assert.deepEqual(cms.audit(root_).events.slice(0, 3).map(e => e.action), ['release.withdrawn', 'release.rolled_back', 'release.exported']);

  // Same state after a restart.
  const before = cms.list();
  cms = open();
  assert.deepEqual(cms.list(), before);
  assert.equal(cms.verify().releases, 4);

  // A crash after a stored record and before its event: the next start completes the audit.
  const last = fs.readdirSync(roots.auditRoot).sort().at(-1);
  const events = JSON.parse(fs.readFileSync(path.join(roots.auditRoot, last)));
  fs.rmSync(path.join(roots.auditRoot, last));
  fs.writeFileSync(checkpointFile, JSON.stringify({schema_version: 1, event_count: events.length - 1, head: events.at(-2).event_hash}));
  cms = open();
  assert.equal(cms.verify().events, events.length);
  assert.equal(cms.audit(root_).events[0].action, 'release.withdrawn');
  // A crash between the event and its checkpoint.
  fs.writeFileSync(checkpointFile, JSON.stringify({schema_version: 1, event_count: events.length - 1, head: events.at(-2).event_hash}));
  assert.equal(open().verify().events, events.length);

  // Altered release, then altered audit.
  const released = dir('output/releases/000001/pages/article-essai.fr.html');
  fs.writeFileSync(released, 'altéré');
  assert.throws(() => open().verify(), /Altered release 1/);
  const auditFile = path.join(roots.auditRoot, last);
  fs.writeFileSync(auditFile, fs.readFileSync(auditFile, 'utf8').replace('"alice"', '"mallory"'));
  assert.throws(open, /mismatch/);
} finally {
  fs.rmSync(root, {recursive: true, force: true});
}
console.log('CMS workflow PASS');
