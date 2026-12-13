// Authenticated HTTP routes of the article workflow.
import {authorizeCmsRequest} from './public-cms-request-authorization.mjs';
import {cmsPermissions} from './public-cms-permissions.mjs';
import {CmsWorkflowError} from './public-cms-workflow.mjs';

const BASE = '/api/cms/workflow';
// path -> [method, permission, exact body keys]
const STEPS = {
  [BASE]: ['GET', 'draft:read', [], 'list'],
  [`${BASE}/audit`]: ['GET', 'audit:read', [], 'audit'],
  [`${BASE}/save`]: ['POST', 'draft:edit', ['previous_id', 'article'], 'save'],
  [`${BASE}/preview`]: ['POST', 'draft:preview', ['id', 'locale'], 'preview'],
  [`${BASE}/submit`]: ['POST', 'draft:submit', ['id'], 'submit'],
  [`${BASE}/decide`]: ['POST', 'draft:review', ['id', 'decision', 'comment'], 'decide'],
  [`${BASE}/publish`]: ['POST', 'release:export', ['id', 'expected_release'], 'publish'],
  [`${BASE}/rollback`]: ['POST', 'release:export', ['id', 'expected_release', 'reason'], 'rollback'],
  [`${BASE}/withdraw`]: ['POST', 'release:export', ['id', 'expected_release', 'reason'], 'withdraw'],
};
export const WORKFLOW_ROUTES = new Set(Object.keys(STEPS));

const reply = (status, body) => ({
  status,
  headers: {'Cache-Control': 'no-store', 'Content-Type': 'application/json', 'X-Content-Type-Options': 'nosniff'},
  body: {...body, publication_authorized: false},
});

function parse(body, keys) {
  let input;
  try { input = JSON.parse(body); } catch { return null; }
  if (!input || typeof input !== 'object' || Array.isArray(input)) return null;
  return Object.keys(input).length === keys.length && keys.every(key => Object.hasOwn(input, key)) ? input : null;
}

export function createWorkflowHttpHandler({workflow, sessions, accounts, csrf, origin}) {
  return function handle({path, method, headers, body}) {
    if (!WORKFLOW_ROUTES.has(path)) return reply(404, {error: 'Not found'});
    const [expectedMethod, permission, keys, name] = STEPS[path];
    if (method !== expectedMethod) return reply(405, {error: 'Method denied'});
    let actor;
    try { actor = authorizeCmsRequest({headers, method, action: permission}, {sessions, accounts, csrf, origin}); } catch { return reply(403, {error: 'Access denied'}); }
    const input = method === 'POST' ? parse(body, keys) : {};
    if (!input) return reply(400, {error: 'Invalid body'});
    try {
      const result = name === 'list' ? {...workflow.list(), actor, permissions: cmsPermissions(actor.role)} : workflow[name](actor, input);
      return reply(200, result);
    } catch (error) {
      if (error instanceof CmsWorkflowError) return reply(error.status, {error: error.message, ...error.details});
      return reply(503, {error: 'Service unavailable'});
    }
  };
}
