// Article workspace. The server decides every permission and transition; this page only shows them.
const $ = id => document.getElementById(id);
const STATES = {DRAFT: 'Brouillon', SUBMITTED: 'En revue', APPROVED: 'Approuvée', CHANGES_REQUESTED: 'À corriger'};
const ROLES = {viewer: 'lecture', editor: 'rédaction', reviewer: 'relecture', administrator: 'administration'};
const EVENTS = {
  'draft.created': 'Article créé', 'draft.updated': 'Version enregistrée', 'draft.submitted': 'Envoyée en revue',
  'review.approved': 'Approuvée', 'review.changes_requested': 'Correction demandée', 'release.exported': 'Publiée localement',
  'release.rolled_back': 'Retour à cette version', 'release.withdrawn': 'Retirée de la publication locale',
};
let csrf = null;
let data = null;
let selected = null;
let baseId = null; // version the open text started from
let dirty = false;
let pendingDecision = null;

function node(tag, text, attributes = {}) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  return element;
}
const short = id => id.slice(0, 8);
const when = iso => new Date(iso).toLocaleString('fr-FR', {dateStyle: 'medium', timeStyle: 'short'});
const can = permission => data.permissions.includes(permission);

function notice(text, tone = 'info') {
  $('status').textContent = text;
  $('status').dataset.tone = tone;
}

async function request(path, body) {
  const response = await fetch(path, {
    method: body === undefined ? 'GET' : 'POST', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
    ...(body === undefined ? {} : {headers: {'Content-Type': 'application/json', 'X-DSIG-CSRF': csrf}, body: JSON.stringify(body)}),
  });
  const result = await response.json();
  if (response.ok) return result;
  const error = Error(result.error === 'Access denied' ? 'Action refusée : session expirée ou droit insuffisant.' : result.error);
  error.status = response.status;
  error.details = result;
  throw error;
}

// Every button goes through here: one action at a time, and an error is always shown.
let busy = false;
async function run(action) {
  if (busy) return;
  busy = true;
  try { await action(); } catch (error) {
    notice(error.message || 'Service indisponible.', 'error');
    $('status').focus();
  } finally { busy = false; }
}
function button(label, action, {light = false} = {}) {
  const element = node('button', label, {type: 'button', ...(light ? {class: 'light'} : {})});
  element.addEventListener('click', () => run(action));
  return element;
}

// --- list and detail ---
async function refresh(slug = selected) {
  data = await request('/api/cms/workflow');
  selected = data.articles.some(article => article.slug === slug) ? slug : null;
  $('actor').textContent = `${data.actor.id} — ${ROLES[data.actor.role]}`;
  $('new').hidden = !can('draft:edit');
  $('show-audit').hidden = !can('audit:read');
  $('articles').replaceChildren(...data.articles.map(article => {
    const item = node('li');
    const open = button(article.versions[0].title, () => { if (!leaveEditor()) return; selected = article.slug; closePanels(); render(); notice(`Article ${article.slug}.`); });
    open.append(node('small', `${STATES[article.versions[0].state]}${article.published_id ? ' · publié localement' : ''}`));
    open.setAttribute('aria-current', String(article.slug === selected));
    item.append(open);
    return item;
  }));
  render();
}

function render() {
  for (const [index, open] of [...$('articles').querySelectorAll('button')].entries()) open.setAttribute('aria-current', String(data.articles[index].slug === selected));
  const article = data.articles.find(item => item.slug === selected);
  $('detail').hidden = !article;
  if (!article) return;
  $('detail-title').textContent = article.slug;
  $('detail-state').textContent = article.published_id ? `Version publiée localement : ${short(article.published_id)}` : 'Aucune version publiée localement.';
  $('versions').replaceChildren(...article.versions.map(version => versionRow(article, version)));
  $('history').replaceChildren(...article.history.map(eventItem));
}

function eventItem(event) {
  return node('li', `${when(event.at)} — ${EVENTS[event.action] ?? event.action} — ${event.slug ? `${event.slug} ` : ''}${short(event.id)} — ${event.actor}`);
}

function versionRow(article, version) {
  const row = node('tr');
  const title = node('td', version.title);
  title.append(node('br'), node('small', `${short(version.id)} · ${when(version.at)}`));
  const state = node('td');
  state.append(node('span', STATES[version.state], {class: 'badge', 'data-state': version.state}));
  if (article.published_id === version.id) state.append(' ', node('span', 'Publiée localement', {class: 'badge', 'data-state': 'PUBLISHED'}));
  if (version.reviewed_by) state.append(node('br'), node('small', `par ${version.reviewed_by}${version.comment ? ` : ${version.comment}` : ''}`));
  const actions = node('td');
  const isHead = article.head_id === version.id;
  if (can('draft:preview')) actions.append(button('Aperçu', () => preview(version.id), {light: true}));
  if (can('draft:edit')) actions.append(button(isHead ? 'Modifier' : 'Reprendre ce texte', () => edit(article, version.id), {light: true}));
  if (can('draft:submit') && isHead && version.state === 'DRAFT') actions.append(button('Envoyer en revue', async () => { if (leaveEditor()) await step('submit', {id: version.id}, 'Version envoyée en revue.'); }));
  if (can('draft:review') && isHead && version.state === 'SUBMITTED') {
    actions.append(button('Approuver', () => ask({title: `Approuver la version ${short(version.id)}`, help: 'L’approbation ne publie rien.', label: 'Commentaire (facultatif)', confirm: 'Approuver',
      send: comment => step('decide', {id: version.id, decision: 'APPROVED', comment}, 'Version approuvée.')})));
    actions.append(button('Demander une correction', () => ask({title: `Demander une correction de la version ${short(version.id)}`, help: 'L’auteur devra enregistrer une nouvelle version.', label: 'Ce qui doit changer', required: true, confirm: 'Envoyer la demande',
      send: comment => step('decide', {id: version.id, decision: 'CHANGES_REQUESTED', comment}, 'Correction demandée.')}), {light: true}));
  }
  if (can('release:export')) {
    const expected = data.current_release;
    const local = 'Écrit dans le dossier privé de cette machine. Le site public n’est pas modifié.';
    if (version.state === 'APPROVED' && !version.released) actions.append(button('Publier localement', () => ask({title: `Publier localement la version ${short(version.id)}`, help: local, confirm: 'Publier localement',
      send: () => step('publish', {id: version.id, expected_release: expected}, 'Version publiée localement. Le site public n’est pas modifié.')})));
    if (version.released && article.published_id !== version.id) actions.append(button('Revenir à cette version', () => ask({title: `Revenir à la version ${short(version.id)}`, help: local, label: 'Motif', required: true, confirm: 'Revenir à cette version',
      send: reason => step('rollback', {id: version.id, expected_release: expected, reason}, 'Version précédente rétablie localement.')})));
    if (article.published_id === version.id) actions.append(button('Retirer', () => ask({title: `Retirer ${article.slug} de la publication locale`, help: local, label: 'Motif', required: true, confirm: 'Retirer',
      send: reason => step('withdraw', {id: version.id, expected_release: expected, reason}, 'Article retiré de la publication locale.')}), {light: true}));
  }
  row.append(title, node('td', version.author), state, actions);
  return row;
}

async function step(name, body, message) {
  try { await request(`/api/cms/workflow/${name}`, body); } catch (error) {
    if (error.status === 409) await refresh();
    throw error;
  }
  closePanels();
  await refresh();
  notice(message, 'success');
}

// --- confirmation with an optional reason ---
function ask({title, help, label, required = false, confirm, send}) {
  closePanels();
  pendingDecision = send;
  $('decision-title').textContent = title;
  $('decision-help').textContent = help;
  $('reason-label').textContent = label ?? '';
  $('reason').value = '';
  $('reason').hidden = $('reason-label').hidden = !label;
  $('reason').required = required;
  $('decision-confirm').textContent = confirm;
  $('decision').hidden = false;
  $(label ? 'reason' : 'decision-confirm').focus();
}
$('decision').addEventListener('submit', event => { event.preventDefault(); run(() => pendingDecision($('reason').value)); });
$('decision-cancel').addEventListener('click', () => { $('decision').hidden = true; });

// --- preview ---
async function preview(id) {
  const pages = await Promise.all(['fr', 'en'].map(locale => request('/api/cms/workflow/preview', {id, locale})));
  $('decision').hidden = $('audit').hidden = true;
  $('preview-version').textContent = `Version ${short(id)}`;
  $('preview-languages').replaceChildren(...pages.map(page => {
    const article = node('article', undefined, {lang: page.locale});
    article.append(node('h3', page.title), node('p', page.description));
    for (const section of page.sections) article.append(node('h4', section.title), node('p', section.text));
    return article;
  }));
  $('preview').hidden = false;
  $('preview').scrollIntoView({block: 'start'});
  notice('Aperçu affiché.');
}

// --- editor ---
const fields = {};
function field(parent, label, max, {multiline = false} = {}) {
  const wrap = node('label', label);
  const input = node(multiline ? 'textarea' : 'input', undefined, {maxlength: max, required: ''});
  if (multiline) input.rows = 4;
  wrap.append(input);
  parent.append(wrap);
  return input;
}
function buildEditor() {
  for (const [lang, label] of [['fr', 'Français'], ['en', 'Anglais']]) {
    const panel = node('fieldset');
    panel.append(node('legend', label));
    const entry = {title: field(panel, 'Titre', 140), description: field(panel, 'Description', 320, {multiline: true}), sections: [], list: node('div')};
    entry.title.lang = entry.description.lang = lang;
    entry.add = node('button', 'Ajouter une section', {type: 'button', class: 'light'});
    entry.add.addEventListener('click', () => { addSection(lang); dirty = true; });
    panel.append(entry.list, entry.add);
    $('languages').append(panel);
    fields[lang] = entry;
  }
}
function updateSections(entry) {
  entry.add.disabled = entry.sections.length >= 12;
  entry.sections.forEach((section, index) => {
    section.legend.textContent = `Section ${index + 1}`;
    section.remove.disabled = entry.sections.length === 1;
  });
}
function addSection(lang, title = '', content = '') {
  const entry = fields[lang];
  const group = node('fieldset');
  const section = {legend: node('legend'), remove: node('button', 'Supprimer la section', {type: 'button', class: 'light'})};
  group.append(section.legend);
  section.title = field(group, 'Titre de section', 100);
  section.content = field(group, 'Contenu', 800, {multiline: true});
  section.title.lang = section.content.lang = lang;
  section.title.value = title;
  section.content.value = content;
  section.remove.addEventListener('click', () => {
    entry.sections.splice(entry.sections.indexOf(section), 1);
    group.remove();
    dirty = true;
    updateSections(entry);
  });
  group.append(section.remove);
  entry.list.append(group);
  entry.sections.push(section);
  updateSections(entry);
}
function openEditor(title, article) {
  closePanels();
  for (const lang of ['fr', 'en']) {
    const entry = fields[lang];
    entry.sections = [];
    entry.list.replaceChildren();
    entry.title.value = article?.[lang].title ?? '';
    entry.description.value = article?.[lang].description ?? '';
    for (const [heading, text] of article?.[lang].sections ?? [['', '']]) addSection(lang, heading, text);
  }
  $('slug').value = article?.slug ?? '';
  $('slug').readOnly = Boolean(article);
  $('editor-title').textContent = title;
  $('editor').hidden = false;
  dirty = false;
  (article ? fields.fr.title : $('slug')).focus();
}
async function edit(article, id) {
  if (!leaveEditor()) return;
  const text = await request(`/api/cms/articles/${id}`);
  openEditor(`Modifier ${article.slug}`, text);
  baseId = article.head_id;
  notice(id === article.head_id ? 'Texte chargé.' : 'Ancien texte chargé. Enregistrez pour en faire la nouvelle version.');
}
function leaveEditor() {
  return $('editor').hidden || !dirty || confirm('Fermer sans enregistrer vos modifications ?');
}
function closePanels() {
  for (const id of ['editor', 'conflict', 'preview', 'decision', 'audit']) $(id).hidden = true;
  dirty = false;
}
async function save() {
  // The server accepts single-line plain text only.
  const clean = input => input.value.replace(/\s+/g, ' ').trim();
  const language = entry => ({title: clean(entry.title), description: clean(entry.description), sections: entry.sections.map(s => [clean(s.title), clean(s.content)])});
  const article = {slug: $('slug').value.trim(), fr: language(fields.fr), en: language(fields.en)};
  let saved;
  try { saved = await request('/api/cms/workflow/save', {previous_id: baseId, article}); } catch (error) {
    if (error.status === 409 && error.details.current_id) {
      $('conflict').hidden = false;
      $('conflict').dataset.current = error.details.current_id;
      $('conflict-text').textContent = `${error.details.current_author} a enregistré la version ${short(error.details.current_id)} entre-temps. Votre texte est toujours dans ce formulaire.`;
    }
    throw error;
  }
  closePanels();
  await refresh(saved.slug);
  notice(saved.unchanged ? 'Texte identique : aucune nouvelle version.' : `Brouillon enregistré : version ${short(saved.id)}.`, 'success');
}
$('editor').addEventListener('input', () => { dirty = true; });
$('editor').addEventListener('submit', event => { event.preventDefault(); run(save); });
$('cancel').addEventListener('click', () => { if (leaveEditor()) { closePanels(); notice('Édition fermée.'); } });
$('conflict-view').addEventListener('click', () => run(() => preview($('conflict').dataset.current)));
$('conflict-replace').addEventListener('click', () => run(async () => {
  baseId = $('conflict').dataset.current;
  $('conflict').hidden = true;
  await save();
}));
$('new').addEventListener('click', () => {
  if (!leaveEditor()) return;
  selected = null;
  openEditor('Nouvel article', null);
  baseId = null;
  render();
  notice('Remplissez les deux langues.');
});

// --- audit and session ---
$('show-audit').addEventListener('click', () => run(async () => {
  const audit = await request('/api/cms/workflow/audit');
  closePanels();
  $('audit-summary').textContent = `${audit.total} événements. Les 200 derniers sont affichés.`;
  $('audit-events').replaceChildren(...audit.events.map(eventItem));
  $('audit').hidden = false;
  notice('Journal affiché.');
}));
$('logout').addEventListener('click', () => run(async () => {
  if (!leaveEditor()) return;
  await request('/api/cms/logout', {});
  dirty = false;
  location.assign('/cms/login');
}));
window.addEventListener('beforeunload', event => { if (dirty) event.preventDefault(); });
// A page restored from the browser history may belong to a closed session.
window.addEventListener('pageshow', event => { if (event.persisted) location.reload(); });

buildEditor();
run(async () => {
  try { csrf = (await request('/api/cms/session')).csrf; } catch (error) {
    if (error.status === 401) { location.replace('/cms/login'); return; }
    throw error;
  }
  await refresh();
  notice(data.articles.length ? 'Choisissez un article.' : 'Aucun article.');
});
