/**
 * Plans: what a purchase is recorded as, and what an upgrade changes.
 *
 * Until 2.0 a plan carried daily caps for the job search this Worker proxied.
 * That search is gone, so a plan is a name — but the name is still what
 * `/v1/licence` returns and the app shows, so a purchase must record the plan
 * it paid for and a plan change must move it.
 *
 * Runs against a real SQLite D1, so what is asserted is what the Worker's SQL
 * actually wrote rather than what a stub believed it wrote.
 *
 * Run: node test/plans.test.mjs
 */
import assert from 'node:assert';
import { PLANS, planKeyFor, planForEvent, planForPriceId } from '../src/plans.js';
import { makeD1 } from './d1.mjs';
import { deliver } from './paddle-sign.mjs';

let passed = 0, failed = 0;

async function test(name, fn) {
  try { await fn(); console.log(`  ok   ${name}`); passed++; }
  catch (e) { console.log(`  FAIL ${name}\n       ${e.message}`); failed++; }
}

const ENV = {
  PADDLE_PRICE_STANDARD: 'pri_standard_monthly,pri_standard_annual',
  PADDLE_PRICE_GLOBAL: 'pri_global_monthly',
};

const licences = (db) => db.query('SELECT * FROM licences ORDER BY created_at, rowid');

async function post(env, db, event) {
  return (await deliver({ ...env, DB: db }, event)).out;
}

let seq = 0;
function subEvent(type, priceId, id = 'sub_1', eventId = `evt_${++seq}`) {
  return {
    event_id: eventId, event_type: type,
    data: { id, items: priceId ? [{ price: { id: priceId, billing_cycle: { interval: 'month' } } }] : [] },
  };
}

await test('the plan names are the ones the admin console offers', () => {
  // app/core/admin.py PLANS must spell these exactly, or a minted code names a
  // plan this Worker does not know.
  assert.deepEqual(Object.keys(PLANS).sort(), ['global', 'owner', 'standard', 'trial']);
});

await test('the owner plan exists and is not for sale', () => {
  // Spencer must be able to run the shipped app on his own machines without
  // buying it.
  assert.ok(PLANS.owner, 'the developer needs a licence that is not a purchase');
  assert.equal(PLANS.owner.priceEnv, undefined, 'no Paddle price may map to it');
  assert.equal(PLANS.trial.priceEnv, undefined, 'a trial is granted by code, not bought');
});

await test('planKeyFor keeps a known plan and falls back for an unknown one', () => {
  assert.equal(planKeyFor('owner'), 'owner');
  assert.equal(planKeyFor('no_such_plan'), 'standard');
});

console.log('price id mapping');

await test('a configured price id maps to its plan', () => {
  assert.equal(planForPriceId(ENV, 'pri_global_monthly'), 'global');
  assert.equal(planForPriceId(ENV, 'pri_standard_monthly'), 'standard');
});

await test('one plan can have several price ids (monthly, annual, currencies)', () => {
  assert.equal(planForPriceId(ENV, 'pri_standard_annual'), 'standard');
});

await test('an unknown price id matches nothing, rather than defaulting here', () => {
  assert.equal(planForPriceId(ENV, 'pri_who_knows'), null);
});

await test('planForEvent reports whether it actually matched', () => {
  const matched = planForEvent(ENV, subEvent('subscription.created', 'pri_global_monthly'));
  assert.equal(matched.plan, 'global');
  assert.equal(matched.matched, true);

  const missed = planForEvent(ENV, subEvent('subscription.created', 'pri_nope'));
  assert.equal(missed.plan, 'standard');   // the fallback
  assert.equal(missed.matched, false);     // and it says so
});

console.log('issuing');

await test('a purchase records the plan it paid for', async () => {
  const db = makeD1();
  await post(ENV, db, subEvent('subscription.created', 'pri_global_monthly'));
  assert.equal(licences(db)[0].plan, 'global');
});

await test('the standard price records the standard plan', async () => {
  const db = makeD1();
  await post(ENV, db, subEvent('subscription.created', 'pri_standard_monthly'));
  assert.equal(licences(db)[0].plan, 'standard');
});

/** Delivers an event with lookups and sending possible, recording what was attempted. */
async function postWatching(db, event) {
  const calls = [], warnings = [];
  const realFetch = globalThis.fetch, realWarn = console.warn, realError = console.error;
  globalThis.fetch = async (url) => { calls.push(String(url)); return new Response('{}'); };
  console.warn = (...args) => warnings.push(JSON.stringify(args));
  console.error = () => {};
  try {
    const out = await post({ ...ENV, RESEND_API_KEY: 're_test', PADDLE_API_KEY: 'pdl_test' },
      db, event);
    return { out, calls, warnings };
  } finally {
    globalThis.fetch = realFetch; console.warn = realWarn; console.error = realError;
  }
}

const withCustomer = (event) => ({ ...event, data: { ...event.data, customer_id: 'ctm_1' } });

await test('an unrecognised price issues NOTHING and sends nothing', async () => {
  // A licence issued on the fallback was a working key, and a welcome email,
  // for something this Worker does not sell.
  const db = makeD1();
  const { out, calls, warnings } = await postWatching(db,
    withCustomer(subEvent('subscription.created', 'pri_unconfigured')));
  assert.equal(out.action, 'unmatched_product');
  assert.equal(out.ok, true, 'acknowledged, so Paddle does not redeliver it forever');
  assert.equal(licences(db).length, 0);
  assert.deepEqual(calls, [], 'no customer lookup and no email were attempted');
  assert.ok(warnings.some((w) => w.includes('pri_unconfigured')),
    'the price id is logged, so the missing configuration can be found');
});

await test('positive control: the same event with a configured price issues and delivers', async () => {
  const db = makeD1();
  const { out, calls } = await postWatching(db,
    withCustomer(subEvent('subscription.created', 'pri_standard_monthly')));
  assert.equal(out.action, 'issued');
  assert.equal(licences(db).length, 1);
  assert.ok(calls.length > 0, 'delivery was attempted');
});

await test('an existing licence is still reactivated by an event with an unrecognised price', async () => {
  const db = makeD1();
  db.sqlite.exec(`INSERT INTO licences (licence_key, tier, status, paddle_subscription_id, plan)
                  VALUES ('DAWN-BYHAND', 'managed', 'expired', 'sub_hand', 'standard')`);
  const { out } = await postWatching(db,
    subEvent('subscription.activated', 'pri_unconfigured', 'sub_hand'));
  assert.equal(out.action, 'reactivated');
  assert.equal(licences(db)[0].status, 'active');
  assert.equal(licences(db).length, 1);
});

console.log('upgrading and downgrading');

await test('an upgrade moves the plan', async () => {
  const db = makeD1();
  await post(ENV, db, subEvent('subscription.created', 'pri_standard_monthly'));
  assert.equal(licences(db)[0].plan, 'standard');

  const out = await post(ENV, db,
    subEvent('subscription.updated', 'pri_global_monthly'));
  assert.equal(out.action, 'plan_changed');
  assert.equal(out.from, 'standard');
  assert.equal(out.to, 'global');
  assert.equal(licences(db)[0].plan, 'global');
});

await test('a downgrade moves it back', async () => {
  const db = makeD1();
  await post(ENV, db, subEvent('subscription.created', 'pri_global_monthly'));
  await post(ENV, db, subEvent('subscription.updated', 'pri_standard_monthly'));
  assert.equal(licences(db)[0].plan, 'standard');
});

await test('an update that is NOT a plan change writes nothing', async () => {
  // subscription.updated fires for a new card or a billing address too.
  const db = makeD1();
  await post(ENV, db, subEvent('subscription.created', 'pri_global_monthly'));
  const out = await post(ENV, db, subEvent('subscription.updated', 'pri_global_monthly'));
  assert.equal(out.action, 'update_no_plan_change');
  assert.equal(licences(db)[0].plan, 'global');
});

await test('an update with an unmatched price does NOT downgrade a paying customer', async () => {
  // A fallback here would record a Global customer as Standard because
  // someone forgot to configure a price id.
  const db = makeD1();
  await post(ENV, db, subEvent('subscription.created', 'pri_global_monthly'));
  const out = await post(ENV, db, subEvent('subscription.updated', 'pri_not_configured'));
  assert.equal(out.action, 'update_unmatched_ignored');
  assert.equal(licences(db)[0].plan, 'global');
});

await test('an update for a subscription with no licence is acknowledged, not retried', async () => {
  // Returning non-2xx would make Paddle redeliver this forever.
  const db = makeD1();
  const out = await post(ENV, db, subEvent('subscription.updated', 'pri_global_monthly', 'sub_unknown'));
  assert.equal(out.action, 'update_no_licence');
  assert.equal(out.ok, true);
});

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
