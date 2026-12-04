/**
 * Dawnlist licensing Worker.
 *
 * Answers one question for the desktop app — "is this licence real, and how
 * was it got?" — and does the bookkeeping behind it: Paddle subscriptions,
 * Apple and Microsoft Store purchases, codes minted in /admin, licence email
 * delivery and retention.
 *
 * WHY THE NAME STILL SAYS "feed". The Worker, its route and its D1 database
 * were created under that name, and renaming a deployed Worker changes its
 * workers.dev URL, which every shipped build has baked in. From 2.0 the app
 * reads postings the user brings (their own job-alert emails, pasted adverts),
 * so nothing here fetches, meters or caches postings any more. The search and
 * plan routes were removed in 2.0 and now answer 404.
 *
 * Pattern reuse: paddle-license-webhook-worker, easypost-mobile-proxy, the
 * wren comp-codes Worker. READ WEBHOOK-RUNBOOK.md before touching anything
 * Paddle-related; that Worker broke four times and the runbook says why.
 *
 * WHAT THIS WORKER DELIBERATELY DOES NOT DO: run inference.
 *
 * Dawnlist is bring-your-own-key. Job descriptions, the fit brief and the
 * background factsheet are the user's employment history, and proxying them
 * through here would make Spencer a processor of every buyer's career record —
 * with the retention, breach-notification and international-transfer duties
 * that follow. The app calls Anthropic directly on the user's own key, so none
 * of that data touches this service at all. An inference proxy was built and
 * removed on 2026-09-06; do not reintroduce it as a convenience.
 *
 * Logging rule, and it is load-bearing for the store privacy labels: log
 * COUNTS, never CONTENT. No job descriptions, no CVs, no personal text are
 * ever written to a log line.
 */

import { newLicenceKey } from './paddle.js';
import { handlePaddleWebhook } from './paddle.js';
import { handleAdmin, handleRedeem } from './codes.js';
import { handleApple } from './apple.js';
import { handleMicrosoft, handleTicket } from './microsoft.js';
import { hasExpired } from './plans.js';
import { purgeExpired } from './retention.js';

class HttpError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const json = (body, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8' },
  });

// ---------------------------------------------------------------------------
// Licence
// ---------------------------------------------------------------------------

async function authenticate(env, request) {
  const key = (request.headers.get('authorization') || '').replace(/^Bearer\s+/i, '').trim();
  if (!key) throw new HttpError(401, 'no_licence', 'Missing licence key');

  const row = await env.DB.prepare(
    `SELECT licence_key, tier, status, plan, expires_at
       FROM licences WHERE licence_key = ?1`
  ).bind(key).first();

  if (!row) throw new HttpError(403, 'unknown_licence', 'Licence not recognised');
  if (row.status !== 'active') {
    throw new HttpError(403, 'licence_inactive', `Licence is ${row.status}`);
  }
  // Checked here, on every request, rather than by a job that flips a status:
  // a job that fails or runs late leaves an expired licence working, and this
  // cannot. The same code the app already shows for an inactive licence, so it
  // needs no new handling to say so.
  if (hasExpired(row.expires_at)) {
    const ends = Date.parse(row.expires_at);
    throw new HttpError(403, 'licence_inactive', Number.isNaN(ends)
      ? 'Licence expiry date cannot be read'
      : `Licence expired on ${new Date(ends).toISOString().slice(0, 10)}`);
  }
  return row;
}

/**
 * Whether the SERVICE is up. Reads nothing and authenticates nobody — which is
 * exactly why it must never be used to verify a licence (see handleLicence).
 */
async function handleHealth() {
  return json({ ok: true });
}

/**
 * Whether this licence is real, and — the load-bearing part — HOW IT WAS GOT.
 *
 * WHY THIS EXISTS AT ALL. `/health` answers for the SERVICE, not the caller:
 * it takes no request, reads no Authorization header, and returns 200 to
 * anybody. The desktop app was verifying licences against it — sending a
 * Bearer key and reading the status — so EVERY string typed into the licence
 * box verified, and `entitlement.check()` reported "licence verified" for all
 * of them. The paid routes of the time still refused, so nothing paid was handed over,
 * but the gate was not a gate. Verification needs a route that authenticates.
 *
 * `granted_by_code` is what lets a Mac App Store build honour a comp code
 * without honouring a PURCHASE made outside Apple's commerce. Guideline 3.1.1
 * forbids unlocking purchased content with a key; a free grant is not a
 * purchase, and Wren already ships that distinction on Apple. The client
 * cannot tell one licence string from another, so the answer has to come from
 * here, where `licence_roles.from_code` and `licences.paddle_subscription_id`
 * actually record it.
 */
async function handleLicence(env, request) {
  const licence = await authenticate(env, request);
  const role = await env.DB.prepare(
    'SELECT role, from_code FROM licence_roles WHERE licence_key = ?1'
  ).bind(licence.licence_key).first();
  const origin = await env.DB.prepare(
    'SELECT paddle_subscription_id FROM licences WHERE licence_key = ?1'
  ).bind(licence.licence_key).first();

  return json({
    ok: true,
    status: licence.status,
    plan: licence.plan,
    role: role?.role || 'byo',
    granted_by_code: Boolean(role?.from_code),
    purchased: Boolean(origin?.paddle_subscription_id),
  });
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    try {
      if (url.pathname === '/v1/apple' && request.method === 'POST') return await handleApple(request, env);
      // The Microsoft Store's own till, beside Paddle rather than instead of
      // it. TWO routes because a Store ID key cannot be minted by the client
      // alone: it needs a service ticket from us first. src/microsoft.js has
      // the sequence.
      if (url.pathname === '/v1/microsoft/ticket' && request.method === 'GET') {
        return await handleTicket(env);
      }
      if (url.pathname === '/v1/microsoft' && request.method === 'POST') {
        return await handleMicrosoft(request, env);
      }
      if (url.pathname === '/redeem' && request.method === 'POST') {
        return await handleRedeem(request, env, newLicenceKey);
      }
      if (url.pathname.startsWith('/admin/')) {
        return await handleAdmin(request, env);
      }
      if (url.pathname === '/paddle/webhook' && request.method === 'POST') {
        return await handlePaddleWebhook(request, env, ctx);
      }
      if (url.pathname === '/health') {
        return await handleHealth();
      }
      // Verification, which /health cannot do: it never sees the request.
      if (url.pathname === '/v1/licence' && request.method === 'GET') {
        return await handleLicence(env, request);
      }
      // Includes /v1/search and /v1/plan, removed in 2.0: a 1.x build that
      // still asks gets a plain 404 rather than a route that pretends to work.
      throw new HttpError(404, 'not_found', 'No such route');
    } catch (err) {
      if (err instanceof HttpError) {
        return json({ error: err.code, message: err.message }, err.status);
      }
      // Never leak an upstream body to the client.
      console.error('unhandled', err?.name);
      return json({ error: 'internal', message: 'Unexpected error' }, 500);
    }
  },

  /**
   * The cron trigger in wrangler.jsonc. A retention period is only real if
   * something deletes on it; src/retention.js says what goes and what is
   * deliberately kept.
   */
  async scheduled(controller, env, ctx) {
    ctx.waitUntil(purgeExpired(env));
  },
};
