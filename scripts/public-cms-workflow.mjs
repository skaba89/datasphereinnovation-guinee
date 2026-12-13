// Article life cycle: draft -> review -> approval -> local release -> rollback.
// The audit chain is the single source for authors and order; drafts and review records are immutable files.
import fs from 'node:fs';
import path from 'node:path';
import {randomUUID} from 'node:crypto';
import {requireCmsPermission} from './public-cms-permissions.mjs';
import {requireNewArticleDraft} from './public-cms-new-article.mjs';
import {readNewArticle, saveNewArticle} from './public-cms-new-article-store.mjs';
import {prepareArticlePreview} from './public-cms-article-preview.mjs';
import {readStoredReview, storeVerifiedDecision, storeVerifiedSubmission} from './public-cms-review-store.mjs';
import {reconcileReviewAudit} from './public-cms-review-audit.mjs';
import {appendAuditStore, readAuditStore} from './public-cms-audit-store.mjs';
import {createReleaseStore, requirePrivateDirectory} from './public-cms-release-store.mjs';

const RELEASE_AUDIT = {PUBLISH: 'release.exported', ROLLBACK: 'release.rolled_back', WITHDRAW: 'release.withdrawn'};
const DRAFT_REASONS = {
  'Invalid article text': 'Texte vide, trop long, ou contenant < > ou un retour à la ligne.',
  'Invalid article language': 'Chaque langue demande un titre, une description et 1 à 12 sections.',
  'Invalid section': 'Chaque section demande un titre et un contenu.',
  'Duplicate section heading': 'Deux sections portent le même titre.',
  'Invalid new article slug': 'Identifiant invalide ou déjà utilisé sur le site : article-mots-en-minuscules.',
};
const isHash = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);

export class CmsWorkflowError extends Error {
  constructor(status, message, details = {}) {
    super(message);
    this.status = status;
    this.details = details;
  }
}
const refuse = (status, message, details) => { throw new CmsWorkflowError(status, message, details); };

export function writePrivateFile(file, data) {
  const temporary = path.join(path.dirname(file), `.${randomUUID()}.tmp`);
  const fd = fs.openSync(temporary, 'wx', 0o600);
  try {
    try { fs.writeFileSync(fd, data); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
    fs.renameSync(temporary, file);
  } finally {
    fs.rmSync(temporary, {force: true});
  }
  const directory = fs.openSync(path.dirname(file), 'r');
  try { fs.fsyncSync(directory); } finally { fs.closeSync(directory); }
}

function plainText(value, label, {required}) {
  if (typeof value !== 'string' || value.length > 1000 || /[\u0000-\u0009\u000b-\u001f\u007f]/.test(value)) refuse(400, `${label} : texte invalide (1000 caractères maximum).`);
  if (required && !value.trim()) refuse(400, `${label} obligatoire.`);
  return value.trim();
}

// The caller guarantees a single process on these directories (see the state lock in cms-server.mjs).
export function createCmsWorkflow({articleRoot, reviewRoot, noteRoot, auditRoot, checkpointFile, outputRoot, clock = Date.now}) {
  for (const root of [articleRoot, reviewRoot, noteRoot, auditRoot]) requirePrivateDirectory(root);
  const releases = createReleaseStore(outputRoot);
  let checkpoint = JSON.parse(fs.readFileSync(checkpointFile, 'utf8'));
  const events = readAuditStore(auditRoot, checkpoint);
  const articles = new Map();
  let failed = false;

  const now = () => new Date(clock()).toISOString();

  function article(id) {
    if (!isHash(id)) refuse(400, 'Version invalide.');
    if (!articles.has(id)) {
      try { articles.set(id, readNewArticle(articleRoot, id)); } catch (error) {
        if (error.code === 'ENOENT') refuse(404, 'Version introuvable.');
        throw error;
      }
    }
    return articles.get(id);
  }

  function audit(actorId, action, draftId, occurredAt) {
    const result = appendAuditStore(auditRoot, checkpoint, {actorId, action, draftId, occurredAt});
    events.push(result.event);
    checkpoint = result.checkpoint;
    writePrivateFile(checkpointFile, JSON.stringify(checkpoint) + '\n');
  }

  // If a step stops half-way, refuse further writes: the next start completes the audit from the stored records.
  function write(step) {
    if (failed) refuse(503, 'Écriture interrompue : redémarrez le CMS.');
    try { return step(); } catch (error) {
      if (!(error instanceof CmsWorkflowError)) failed = true;
      throw error;
    }
  }

  function review(id) {
    try { return readStoredReview(reviewRoot, id); } catch (error) {
      if (error.code === 'ENOENT') return null;
      throw error;
    }
  }

  function note(id) {
    try { return JSON.parse(fs.readFileSync(path.join(noteRoot, `${id}.json`), 'utf8')).comment; } catch (error) {
      if (error.code === 'ENOENT') return '';
      throw error;
    }
  }

  const draftEvents = slug => events.filter(e => e.action.startsWith('draft.') && e.action !== 'draft.submitted' && article(e.draft_id).slug === slug);
  const head = slug => draftEvents(slug).at(-1) ?? null;
  const published = slug => releases.current()?.articles[slug] ?? null;
  const everReleased = slug => new Set(releases.list().map(release => release.articles[slug]).filter(Boolean));

  function requireHead(id) {
    const current = head(article(id).slug);
    if (!current) refuse(409, 'Version sans auteur connu : enregistrez-la de nouveau.');
    if (current.draft_id !== id) refuse(409, 'Une version plus récente existe.', {current_id: current.draft_id, current_author: current.actor_id});
  }

  function requireRelease(expected) {
    const number = releases.current()?.number ?? 0;
    if (expected !== number) refuse(409, 'La publication locale a changé. Actualisez.', {current_release: number});
  }

  function release(actor, action, slug, draftId, reason, nextId) {
    const content = {...(releases.current()?.articles ?? {})};
    delete content[slug];
    if (nextId) content[slug] = nextId;
    const occurredAt = now();
    const manifest = releases.append({
      action, slug, draftId, actorId: actor.id, approvedBy: nextId ? review(nextId).reviewed_by : null, reason, occurredAt,
      articles: Object.keys(content).sort().map(name => article(content[name])),
    });
    audit(actor.id, RELEASE_AUDIT[action], draftId, occurredAt);
    return {release: manifest.number, action, slug, draft_id: draftId, deployed: false};
  }

  // Complete the audit after a crash between a stored record and its event.
  function reconcile() {
    for (const name of fs.readdirSync(reviewRoot).filter(file => /^[a-f0-9]{64}\.submission\.json$/.test(file)).sort()) {
      const record = review(name.slice(0, 64));
      article(record.draft_id);
      for (const item of reconcileReviewAudit(record, events, checkpoint.head).missing) audit(item.actor_id, item.action, item.draft_id, now());
    }
    const recorded = events.filter(e => e.action.startsWith('release.'));
    const manifests = releases.list();
    if (recorded.length > manifests.length) throw Error('Release missing from the output directory');
    manifests.forEach((manifest, index) => {
      const action = RELEASE_AUDIT[manifest.action];
      const event = recorded[index];
      if (!event) audit(manifest.actor_id, action, manifest.draft_id, manifest.occurred_at);
      else if (event.action !== action || event.draft_id !== manifest.draft_id || event.actor_id !== manifest.actor_id) throw Error('Release and audit mismatch');
    });
  }
  // The chain may be one event ahead of its checkpoint after a crash.
  checkpoint = {schema_version: 1, event_count: events.length, head: events.at(-1)?.event_hash ?? null};
  writePrivateFile(checkpointFile, JSON.stringify(checkpoint) + '\n');
  reconcile();

  return Object.freeze({
    list() {
      const slugs = new Set(events.filter(e => e.action === 'draft.created').map(e => article(e.draft_id).slug));
      const items = [...slugs].sort().map(slug => {
        const released = everReleased(slug);
        const history = events.filter(e => article(e.draft_id).slug === slug)
          .map(e => ({action: e.action, actor: e.actor_id, at: e.occurred_at, id: e.draft_id}));
        const versions = new Map();
        for (const event of draftEvents(slug)) {
          versions.delete(event.draft_id);
          const record = review(event.draft_id);
          versions.set(event.draft_id, {
            id: event.draft_id, title: article(event.draft_id).fr.title, author: event.actor_id, at: event.occurred_at,
            state: record?.status ?? 'DRAFT', submitted_by: record?.submitted_by ?? null, reviewed_by: record?.reviewed_by ?? null,
            comment: note(event.draft_id), released: released.has(event.draft_id),
          });
        }
        return {slug, head_id: head(slug).draft_id, published_id: published(slug), versions: [...versions.values()].reverse(), history: history.reverse()};
      });
      const current = releases.current();
      return {articles: items, current_release: current?.number ?? 0, releases: releases.list().map(r => ({
        number: r.number, action: r.action, slug: r.slug, draft_id: r.draft_id, actor: r.actor_id, at: r.occurred_at, reason: r.reason,
      })).reverse()};
    },

    save(actor, {previous_id: previousId, article: input}) {
      requireCmsPermission(actor.role, 'draft:edit');
      let draft;
      try { draft = requireNewArticleDraft(input); } catch (error) { refuse(400, DRAFT_REASONS[error.message] ?? 'Brouillon invalide.'); }
      const current = head(draft.slug);
      if ((current?.draft_id ?? null) !== previousId) {
        refuse(409, current ? 'Une version plus récente existe : votre texte n’est pas enregistré.' : 'Cet article n’existe pas encore.',
          {current_id: current?.draft_id ?? null, current_author: current?.actor_id ?? null});
      }
      return write(() => {
        const saved = saveNewArticle(articleRoot, input);
        if (saved.id !== current?.draft_id) audit(actor.id, current ? 'draft.updated' : 'draft.created', saved.id, now());
        return {id: saved.id, slug: saved.slug, unchanged: saved.id === previousId};
      });
    },

    preview(actor, {id, locale}) {
      requireCmsPermission(actor.role, 'draft:preview');
      const {slug, fr, en} = article(id);
      if (!['fr', 'en'].includes(locale)) refuse(400, 'Langue invalide.');
      return prepareArticlePreview({slug, fr, en}, locale);
    },

    submit(actor, {id}) {
      requireCmsPermission(actor.role, 'draft:submit');
      requireHead(id);
      if (review(id)) refuse(409, 'Version déjà envoyée en revue.');
      return write(() => {
        const record = storeVerifiedSubmission(reviewRoot, id, actor);
        audit(actor.id, 'draft.submitted', id, now());
        return {id, state: record.status};
      });
    },

    decide(actor, {id, decision, comment}) {
      requireCmsPermission(actor.role, 'draft:review');
      if (!['APPROVED', 'CHANGES_REQUESTED'].includes(decision)) refuse(400, 'Décision invalide.');
      const text = plainText(comment, 'Commentaire', {required: decision === 'CHANGES_REQUESTED'});
      requireHead(id);
      const pending = review(id);
      if (pending?.status !== 'SUBMITTED') refuse(409, 'Cette version n’attend pas de décision.');
      // A role change must not let someone approve their own text.
      const authors = draftEvents(article(id).slug).filter(e => e.draft_id === id).map(e => e.actor_id);
      if (pending.submitted_by === actor.id || authors.includes(actor.id)) refuse(403, 'L’auteur d’une version ne peut pas la valider.');
      return write(() => {
        writePrivateFile(path.join(noteRoot, `${id}.json`), JSON.stringify({comment: text}) + '\n');
        const record = storeVerifiedDecision(reviewRoot, id, actor, decision);
        audit(actor.id, decision === 'APPROVED' ? 'review.approved' : 'review.changes_requested', id, now());
        return {id, state: record.status};
      });
    },

    publish(actor, {id, expected_release: expected}) {
      requireCmsPermission(actor.role, 'release:export');
      const {slug} = article(id);
      requireRelease(expected);
      if (review(id)?.status !== 'APPROVED') refuse(409, 'Seule une version approuvée peut être publiée localement.');
      if (everReleased(slug).has(id)) refuse(409, 'Version déjà publiée localement : utilisez le retour à une version.');
      return write(() => release(actor, 'PUBLISH', slug, id, '', id));
    },

    rollback(actor, {id, expected_release: expected, reason}) {
      requireCmsPermission(actor.role, 'release:export');
      const {slug} = article(id);
      const text = plainText(reason, 'Motif', {required: true});
      requireRelease(expected);
      if (!everReleased(slug).has(id) || published(slug) === id) refuse(409, 'Choisissez une version déjà publiée localement, différente de la version en cours.');
      if (review(id)?.status !== 'APPROVED') refuse(409, 'Version non approuvée.');
      return write(() => release(actor, 'ROLLBACK', slug, id, text, id));
    },

    withdraw(actor, {id, expected_release: expected, reason}) {
      requireCmsPermission(actor.role, 'release:export');
      const {slug} = article(id);
      const text = plainText(reason, 'Motif', {required: true});
      requireRelease(expected);
      if (published(slug) !== id) refuse(409, 'Cette version n’est pas publiée localement.');
      return write(() => release(actor, 'WITHDRAW', slug, id, text, null));
    },

    audit(actor) {
      requireCmsPermission(actor.role, 'audit:read');
      return {total: events.length, head: checkpoint.head, events: events.slice(-200).reverse().map(e => ({
        action: e.action, actor: e.actor_id, at: e.occurred_at, id: e.draft_id, slug: article(e.draft_id).slug,
      }))};
    },

    verify: () => ({events: events.length, releases: releases.verifyFiles()}),
  });
}
