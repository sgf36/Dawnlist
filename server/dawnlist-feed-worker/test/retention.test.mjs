/**
 * What is deleted on the schedule, what is kept, and what is never stored.
 * Run: node test/retention.test.mjs
 *
 * What these protect, in one line each:
 *   - failed-attempt rows go after two days, webhook events after ninety;
 *   - a licence record goes 365 days after its subscription ended, with every
 *     row linked to it, and never while it is live or its end date unknown;
 *   - the admin audit keeps its rows but stops naming a purged licence;
 *   - the purge is wired to a cron trigger, not merely written;
 *   - a failed redemption stores a hash of the address, never the address.
 */
import assert from 'node:assert';
import { readFileSync } from 'node:fs';
import worker from '../src/index.js';
import { clientHash, handleRedeem, maskKey } from '../src/codes.js';
import { newLicenceKey } from '../src/paddle.js';
import { purgeExpired } from '../src/retention.js';
import { makeD1 } from './d1.mjs';

let passed = 0, failed = 0;
async function test(name, fn) {
  try { await fn(); console.log(`  ok   ${name}`); passed++; }
  catch (e) { console.log(`  FAIL ${name}\n       ${e.message}`); failed++; }
}

const NOW = new Date('2026-09-11T12:00:00Z');

/** Rows either side of each cutoff, measured from NOW. */
function seedAges(db) {
  db.sqlite.exec("INSERT INTO licences (licence_key, tier) VALUES ('L1', 'managed')");
  const attempt = db.sqlite.prepare(
    'INSERT INTO code_attempts (client_hash, day, failures) VALUES (?, ?, 1)');
  for (const day of ['2026-09-11', '2026-09-10', '2026-09-09', '2026-09-08', '2026-08-01']) {
    attempt.run(`hash-${day}`, day);
  }
  const event = db.sqlite.prepare(
    "INSERT INTO webhook_events (event_id, event_type, action, received_at) VALUES (?, 't', 'a', ?)");
  for (const [id, at] of [['recent', '2026-09-10 08:00:00'], ['day-89', '2026-06-14 12:00:01'],
                          ['day-91', '2026-06-12 11:59:59'], ['ancient', '2025-01-01 00:00:00']]) {
    event.run(id, at);
  }
}

console.log('the purge');

await test('failed-attempt rows older than two days are deleted, and the last two days kept', async () => {
  const db = makeD1();
  seedAges(db);
  await purgeExpired({ DB: db }, NOW);
  assert.deepEqual(db.query('SELECT day FROM code_attempts ORDER BY day').map((r) => r.day),
    ['2026-09-09', '2026-09-10', '2026-09-11']);
});

await test('webhook events older than ninety days are deleted, and newer ones kept', async () => {
  const db = makeD1();
  seedAges(db);
  await purgeExpired({ DB: db }, NOW);
  assert.deepEqual(db.query('SELECT event_id FROM webhook_events ORDER BY event_id').map((r) => r.event_id),
    ['day-89', 'recent']);
});

await test('no usage counts survive the migrations: the servers hold only the licence', async () => {
  const db = makeD1();
  assert.equal(db.query("SELECT COUNT(*) AS n FROM sqlite_master WHERE name = 'usage_daily'")[0].n, 0);
});

await test('the purge logs how many rows went, and nothing that identifies them', async () => {
  const db = makeD1();
  seedAges(db);
  const lines = [];
  const real = console.log;
  console.log = (...a) => lines.push(JSON.stringify(a));
  let counts;
  try { counts = await purgeExpired({ DB: db }, NOW); } finally { console.log = real; }
  assert.equal(counts.code_attempts, 2);
  assert.equal(counts.webhook_events, 2);
  assert.equal(counts.licences, 0, 'the one licence seeded here has no end date');
  assert.equal(lines.length, 1);
  assert.ok(!/hash-|ancient|day-91/.test(lines[0]), lines[0]);
});

console.log('\nthe licence record: 365 days after the subscription ended');

// NOW is 2026-09-11 12:00 UTC, so the cutoff is 2025-09-11 12:00.
const AGO_11_MONTHS = '2025-10-11 12:00:00';
const AGO_13_MONTHS = '2025-08-11 12:00:00';
const AGO_2_YEARS = '2024-09-01 00:00:00';
const iso = (sqliteText) => `${sqliteText.replace(' ', 'T')}.000Z`;

function licence(db, key, { tier = 'managed', status = 'active', sub = null, expires = null } = {}) {
  db.sqlite.prepare(
    `INSERT INTO licences (licence_key, tier, status, paddle_subscription_id, expires_at,
                           plan, delivery_status, delivery_error_code)
     VALUES (?, ?, ?, ?, ?, 'standard', 'failed', 'send_validation_error')`
  ).run(key, tier, status, sub, expires);
}
function paddleSub(db, id, paddleStatus, licenceStatus, updatedAt) {
  db.sqlite.prepare(
    `INSERT INTO paddle_subscriptions (subscription_id, last_event_at, paddle_status,
                                       licence_status, updated_at)
     VALUES (?, '2024-01-01T00:00:00.000000000Z', ?, ?, ?)`
  ).run(id, paddleStatus, licenceStatus, updatedAt);
}
function paddleTxn(db, txn, sub) {
  db.sqlite.prepare(
    'INSERT INTO paddle_transactions (transaction_id, subscription_id, recorded_at) VALUES (?, ?, ?)'
  ).run(txn, sub, AGO_2_YEARS);
}
function appleTxn(db, id, key, status, expires, comp = 0) {
  db.sqlite.prepare(
    `INSERT INTO apple_transactions (original_transaction_id, licence_key, environment, status,
                                     expires_at, created_at, updated_at, offer_identifier, comp)
     VALUES (?, ?, 'Production', ?, ?, ?, ?, ?, ?)`
  ).run(id, key, status, expires, iso(AGO_2_YEARS), iso(AGO_2_YEARS),
        comp ? 'friends' : null, comp);
}
function msTxn(db, user, key, status, expires) {
  db.sqlite.prepare(
    `INSERT INTO microsoft_transactions (user_id, licence_key, product_id, status, expires_at,
                                         created_at, updated_at)
     VALUES (?, ?, '9NTEST', ?, ?, ?, ?)`
  ).run(user, key, status, expires, iso(AGO_2_YEARS), iso(AGO_2_YEARS));
}
function code(db, c, { note, maxUses = 1, revoked = 0, expires = '2030-01-01T00:00:00.000Z',
                       role = 'byo', plan = 'trial' }) {
  db.sqlite.prepare(
    `INSERT INTO codes (code, note, max_uses, revoked, created_at, expires_at, role, plan,
                        code_normalised)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(c, note, maxUses, revoked, iso(AGO_2_YEARS), expires, role, plan,
        c.replace(/[^A-Za-z0-9]/g, '').toUpperCase());
}
function redeemed(db, c, key, role = 'byo') {
  db.sqlite.prepare('INSERT INTO redemptions (code, licence_key, redeemed_at) VALUES (?, ?, ?)')
    .run(c, key, AGO_2_YEARS);
  db.sqlite.prepare('INSERT INTO licence_roles (licence_key, role, from_code) VALUES (?, ?, ?)')
    .run(key, role, c);
}
function audited(db, action, key) {
  db.sqlite.prepare("INSERT INTO admin_audit (at, action, actor_hash, target) VALUES (?, ?, 'actor', ?)")
    .run(AGO_2_YEARS, action, maskKey(key));
}

/** One of every case, by source. Keys say what each one is. */
function seedLicences(db) {
  // Paddle
  licence(db, 'PADDLE-ACTIVE-0001', { sub: 'sub_active' });
  paddleSub(db, 'sub_active', 'active', 'active', AGO_2_YEARS); // old row, live licence
  licence(db, 'PADDLE-PASTDUE-0002', { sub: 'sub_pastdue' });
  paddleSub(db, 'sub_pastdue', 'past_due', 'active', AGO_2_YEARS);
  // Canceled long ago, but the licence was set active again by hand: it is live.
  licence(db, 'PADDLE-RESTORED-0008', { sub: 'sub_restored' });
  paddleSub(db, 'sub_restored', 'canceled', 'expired', AGO_2_YEARS);
  licence(db, 'PADDLE-ENDED11-0003', { status: 'expired', sub: 'sub_11' });
  paddleSub(db, 'sub_11', 'canceled', 'expired', AGO_11_MONTHS);
  paddleTxn(db, 'txn_11', 'sub_11');
  licence(db, 'PADDLE-ENDED13-0004', { status: 'expired', sub: 'sub_13' });
  paddleSub(db, 'sub_13', 'canceled', 'expired', AGO_13_MONTHS);
  paddleTxn(db, 'txn_13a', 'sub_13');
  paddleTxn(db, 'txn_13b', 'sub_13');
  audited(db, 'licence.resend', 'PADDLE-ENDED13-0004');
  licence(db, 'PADDLE-REFUND13-0005', { status: 'refunded', sub: 'sub_refund_13' });
  paddleSub(db, 'sub_refund_13', 'canceled', 'expired', AGO_13_MONTHS);
  licence(db, 'PADDLE-PAUSED-0006', { status: 'expired', sub: 'sub_paused' });
  paddleSub(db, 'sub_paused', 'paused', 'expired', AGO_2_YEARS);
  licence(db, 'PADDLE-ONETIME-REFUND-0007', { tier: 'byo', status: 'refunded', sub: 'txn_once' });
  paddleSub(db, 'txn_once', null, 'active', AGO_2_YEARS);
  paddleTxn(db, 'txn_once', 'txn_once');
  // A canceled subscription that never got a licence (its price matched no plan).
  paddleSub(db, 'sub_nolicence_13', 'canceled', 'expired', AGO_13_MONTHS);
  paddleTxn(db, 'txn_nolicence_13', 'sub_nolicence_13');

  // Apple
  licence(db, 'APPLE-ACTIVE-0101', { expires: '2026-10-01T00:00:00.000Z' });
  appleTxn(db, 'apple_active', 'APPLE-ACTIVE-0101', 'active', '2026-10-01T00:00:00.000Z');
  licence(db, 'APPLE-ENDED11-0102', { status: 'expired', expires: iso(AGO_11_MONTHS) });
  appleTxn(db, 'apple_11', 'APPLE-ENDED11-0102', 'expired', iso(AGO_11_MONTHS));
  licence(db, 'APPLE-ENDED13-0103', { status: 'expired', expires: iso(AGO_13_MONTHS) });
  appleTxn(db, 'apple_13', 'APPLE-ENDED13-0103', 'expired', iso(AGO_13_MONTHS));
  audited(db, 'apple.comp', 'APPLE-ENDED13-0103');
  licence(db, 'APPLE-REVOKED13-0104', { status: 'refunded', expires: iso(AGO_13_MONTHS) });
  appleTxn(db, 'apple_revoked_13', 'APPLE-REVOKED13-0104', 'revoked', iso(AGO_13_MONTHS));
  licence(db, 'APPLE-COMP-0105'); // comp: Apple's period ended long ago, the licence did not
  appleTxn(db, 'apple_comp', 'APPLE-COMP-0105', 'expired', iso(AGO_2_YEARS), 1);
  // The transaction row is written first; one whose licence never was.
  appleTxn(db, 'apple_orphan_13', 'APPLE-ORPHAN-0106', 'expired', iso(AGO_13_MONTHS));

  // Microsoft (an end date with an offset, as the Store may send it)
  licence(db, 'MS-ENDED11-0201', { status: 'expired', expires: '2025-10-11T12:00:00+00:00' });
  msTxn(db, 'ms_11', 'MS-ENDED11-0201', 'Expired', '2025-10-11T12:00:00+00:00');
  licence(db, 'MS-ENDED13-0202', { status: 'expired', expires: '2025-08-11T12:00:00+00:00' });
  msTxn(db, 'ms_13', 'MS-ENDED13-0202', 'Expired', '2025-08-11T12:00:00+00:00');
  licence(db, 'MS-NODATE-0203', { status: 'expired' });
  msTxn(db, 'ms_nodate', 'MS-NODATE-0203', 'Unknown', null);

  // Codes
  code(db, 'DL-TRIAL-ONCE', { note: 'trial for a named person' });
  licence(db, 'CODE-TRIAL13-0301', { tier: 'byo', expires: iso(AGO_13_MONTHS) });
  redeemed(db, 'DL-TRIAL-ONCE', 'CODE-TRIAL13-0301');
  code(db, 'DL-TRIAL-MANY', { note: 'a shared trial code', maxUses: 5 });
  licence(db, 'CODE-TRIAL13-0302', { tier: 'byo', expires: iso(AGO_13_MONTHS) });
  redeemed(db, 'DL-TRIAL-MANY', 'CODE-TRIAL13-0302');
  licence(db, 'CODE-TRIAL11-0303', { tier: 'byo', expires: iso(AGO_11_MONTHS) });
  redeemed(db, 'DL-TRIAL-MANY', 'CODE-TRIAL11-0303');
  code(db, 'DL-REVOKED', { note: 'withdrawn', revoked: 1, expires: null, plan: 'standard' });
  licence(db, 'CODE-REVOKED-0304', { tier: 'byo', status: 'expired' });
  redeemed(db, 'DL-REVOKED', 'CODE-REVOKED-0304');
  code(db, 'DL-ADMIN', { note: 'the console', expires: null, role: 'admin', plan: 'owner' });
  licence(db, 'CODE-ADMIN-0305');
  redeemed(db, 'DL-ADMIN', 'CODE-ADMIN-0305', 'admin');
}

const keys = (db) => db.query('SELECT licence_key FROM licences ORDER BY licence_key')
  .map((r) => r.licence_key);
const column = (db, sql, name) => db.query(sql).map((r) => r[name]);

await test('live licences are kept, whatever their source and however old their rows', async () => {
  const db = makeD1();
  seedLicences(db);
  await purgeExpired({ DB: db }, NOW);
  for (const k of ['PADDLE-ACTIVE-0001', 'PADDLE-PASTDUE-0002', 'PADDLE-RESTORED-0008',
                   'APPLE-ACTIVE-0101',
                   'APPLE-COMP-0105', 'CODE-ADMIN-0305']) {
    assert.ok(keys(db).includes(k), `${k} was deleted`);
  }
  assert.deepEqual(column(db, "SELECT original_transaction_id AS id FROM apple_transactions WHERE original_transaction_id = 'apple_comp'", 'id'),
    ['apple_comp'], 'a comp keeps its Apple row though Apple\'s own period ended two years ago');
  const subs = column(db, 'SELECT subscription_id FROM paddle_subscriptions', 'subscription_id');
  assert.ok(subs.includes('sub_active') && subs.includes('sub_restored'));
});

await test('ended eleven months ago: kept, with every linked row, for each source', async () => {
  const db = makeD1();
  seedLicences(db);
  await purgeExpired({ DB: db }, NOW);
  for (const k of ['PADDLE-ENDED11-0003', 'APPLE-ENDED11-0102', 'MS-ENDED11-0201',
                   'CODE-TRIAL11-0303']) {
    assert.ok(keys(db).includes(k), `${k} was deleted`);
  }
  assert.ok(column(db, 'SELECT subscription_id FROM paddle_subscriptions', 'subscription_id').includes('sub_11'));
  assert.ok(column(db, 'SELECT transaction_id FROM paddle_transactions', 'transaction_id').includes('txn_11'));
  assert.ok(column(db, 'SELECT original_transaction_id AS id FROM apple_transactions', 'id').includes('apple_11'));
  assert.ok(column(db, 'SELECT user_id FROM microsoft_transactions', 'user_id').includes('ms_11'));
  assert.ok(column(db, 'SELECT licence_key FROM redemptions', 'licence_key').includes('CODE-TRIAL11-0303'));
});

await test('Paddle, canceled thirteen months ago: licence, subscription and payments all go', async () => {
  const db = makeD1();
  seedLicences(db);
  await purgeExpired({ DB: db }, NOW);
  for (const k of ['PADDLE-ENDED13-0004', 'PADDLE-REFUND13-0005']) {
    assert.ok(!keys(db).includes(k), `${k} survived`);
  }
  const subs = column(db, 'SELECT subscription_id FROM paddle_subscriptions', 'subscription_id');
  for (const s of ['sub_13', 'sub_refund_13', 'sub_nolicence_13']) assert.ok(!subs.includes(s), s);
  const txns = column(db, 'SELECT transaction_id FROM paddle_transactions', 'transaction_id');
  for (const t of ['txn_13a', 'txn_13b', 'txn_nolicence_13']) assert.ok(!txns.includes(t), t);
});

await test('Apple, ended thirteen months ago: licence and transaction go, revoked ones too', async () => {
  const db = makeD1();
  seedLicences(db);
  await purgeExpired({ DB: db }, NOW);
  for (const k of ['APPLE-ENDED13-0103', 'APPLE-REVOKED13-0104']) assert.ok(!keys(db).includes(k), k);
  const ids = column(db, 'SELECT original_transaction_id AS id FROM apple_transactions', 'id');
  for (const id of ['apple_13', 'apple_revoked_13', 'apple_orphan_13']) assert.ok(!ids.includes(id), id);
});

await test('Microsoft, ended thirteen months ago (an end date with an offset): both rows go', async () => {
  const db = makeD1();
  seedLicences(db);
  await purgeExpired({ DB: db }, NOW);
  assert.ok(!keys(db).includes('MS-ENDED13-0202'));
  assert.ok(!column(db, 'SELECT user_id FROM microsoft_transactions', 'user_id').includes('ms_13'));
});

await test('a code licence that lapsed thirteen months ago goes; its redemption still counts', async () => {
  const db = makeD1();
  seedLicences(db);
  await purgeExpired({ DB: db }, NOW);
  for (const k of ['CODE-TRIAL13-0301', 'CODE-TRIAL13-0302']) {
    assert.ok(!keys(db).includes(k), `${k} survived`);
    assert.equal(db.query('SELECT COUNT(*) AS n FROM licence_roles WHERE licence_key = ?', k)[0].n, 0);
    assert.equal(db.query('SELECT COUNT(*) AS n FROM redemptions WHERE licence_key = ?', k)[0].n, 0,
      'the redemption no longer names the licence');
  }
  assert.deepEqual(column(db, "SELECT COUNT(*) AS n FROM redemptions WHERE code = 'DL-TRIAL-ONCE'", 'n'), [1],
    'the use is still counted');
  const again = await handleRedeem(new Request('https://w/redeem', {
    method: 'POST', body: JSON.stringify({ code: 'DL-TRIAL-ONCE' }),
    headers: { 'cf-connecting-ip': '192.0.2.9', 'content-type': 'application/json' },
  }), { DB: db }, newLicenceKey);
  assert.equal(again.status, 403, 'a single-use code is not reusable because its licence was purged');
});

await test('a code\'s note is cleared only when it names nobody still held and the code is spent', async () => {
  const db = makeD1();
  seedLicences(db);
  await purgeExpired({ DB: db }, NOW);
  const notes = Object.fromEntries(db.query('SELECT code, note FROM codes').map((r) => [r.code, r.note]));
  assert.equal(notes['DL-TRIAL-ONCE'], null, 'spent, and its only licence purged');
  assert.equal(notes['DL-TRIAL-MANY'], 'a shared trial code', 'another licence from it is still held');
  assert.equal(notes['DL-REVOKED'], 'withdrawn', 'its licence has no known end, so it is held');
  assert.equal(notes['DL-ADMIN'], 'the console');
});

await test('an unknown end date is kept, and counted', async () => {
  const db = makeD1();
  seedLicences(db);
  const counts = await purgeExpired({ DB: db }, NOW);
  for (const k of ['PADDLE-PAUSED-0006', 'PADDLE-ONETIME-REFUND-0007', 'MS-NODATE-0203',
                   'CODE-REVOKED-0304']) {
    assert.ok(keys(db).includes(k), `${k} was deleted`);
  }
  assert.ok(column(db, 'SELECT subscription_id FROM paddle_subscriptions', 'subscription_id').includes('sub_paused'));
  assert.ok(column(db, 'SELECT transaction_id FROM paddle_transactions', 'transaction_id').includes('txn_once'));
  assert.ok(column(db, 'SELECT user_id FROM microsoft_transactions', 'user_id').includes('ms_nodate'));
  assert.equal(counts.licences_end_unknown, 4);
});

await test('the admin audit keeps its rows and stops naming a purged licence', async () => {
  const db = makeD1();
  seedLicences(db);
  audited(db, 'licence.resend', 'APPLE-ACTIVE-0101');
  audited(db, 'codes.revoke', 'XXXX-0004'); // a CODE with the same last four: not a licence target
  await purgeExpired({ DB: db }, NOW);
  const rows = db.query('SELECT action, target FROM admin_audit ORDER BY id');
  assert.equal(rows.length, 4, 'no audit row is deleted');
  assert.deepEqual(rows.map((r) => r.target),
    ['purged', 'purged', maskKey('APPLE-ACTIVE-0101'), maskKey('XXXX-0004')]);
});

await test('the counts add up, and a second run finds nothing more to do', async () => {
  const db = makeD1();
  seedLicences(db);
  const first = await purgeExpired({ DB: db }, NOW);
  assert.equal(first.licences, 7);
  assert.equal(first.licence_roles, 2);
  assert.equal(first.redemptions_detached, 2);
  assert.equal(first.code_notes_cleared, 1);
  assert.equal(first.apple_transactions, 3);
  assert.equal(first.microsoft_transactions, 1);
  assert.equal(first.paddle_subscriptions, 3);
  assert.equal(first.paddle_transactions, 3);
  assert.equal(first.admin_audit_redacted, 2);
  const second = await purgeExpired({ DB: db }, NOW);
  for (const [name, n] of Object.entries(second)) {
    if (name !== 'licences_end_unknown') assert.equal(n, 0, `${name} changed on a second run`);
  }
  assert.equal(second.licences_end_unknown, 4);
});

await test('the licence counts are logged, and no key or id with them', async () => {
  const db = makeD1();
  seedLicences(db);
  const lines = [];
  const real = console.log;
  console.log = (...a) => lines.push(JSON.stringify(a));
  try { await purgeExpired({ DB: db }, NOW); } finally { console.log = real; }
  assert.equal(lines.length, 1);
  assert.ok(/licences_end_unknown/.test(lines[0]), lines[0]);
  assert.ok(!/PADDLE-|APPLE-|MS-|CODE-|sub_|txn_|apple_|ms_\d/.test(lines[0].replace(/"[a-z_]+":/g, '')), lines[0]);
});

console.log('\nwired to a schedule');

await test('the scheduled handler runs the purge', async () => {
  const db = makeD1();
  db.sqlite.exec(`INSERT INTO code_attempts (client_hash, day, failures) VALUES ('old', '2000-01-01', 1);
                  INSERT INTO code_attempts (client_hash, day, failures)
                    VALUES ('today', '${new Date().toISOString().slice(0, 10)}', 1);`);
  const pending = [];
  await worker.scheduled({ cron: '17 3 * * *' }, { DB: db }, { waitUntil: (p) => pending.push(p) });
  await Promise.all(pending);
  assert.deepEqual(db.query('SELECT client_hash FROM code_attempts').map((r) => r.client_hash),
    ['today']);
});

await test('wrangler.jsonc declares the cron trigger that calls it', async () => {
  const text = readFileSync(new URL('../wrangler.jsonc', import.meta.url), 'utf8');
  const config = JSON.parse(text.replace(/^\s*\/\/.*$/gm, ''));
  assert.ok(Array.isArray(config.triggers?.crons) && config.triggers.crons.length > 0,
    'a purge nothing schedules is a retention period nobody enforces');
});

console.log('\nwhat a failed redemption stores');

const attemptFrom = (address) => new Request('https://w/redeem', {
  method: 'POST', body: JSON.stringify({ code: 'DL-ZZZZ-ZZZZ-ZZZZ-ZZZZ' }),
  headers: { 'cf-connecting-ip': address, 'content-type': 'application/json' },
});

await test('a failed redemption stores no address', async () => {
  const db = makeD1();
  await handleRedeem(attemptFrom('203.0.113.7'), { DB: db }, newLicenceKey);
  const rows = db.query('SELECT * FROM code_attempts');
  assert.equal(rows.length, 1, 'positive control: the failure was recorded');
  assert.ok(!JSON.stringify(rows).includes('203.0.113.7'));
  assert.match(rows[0].client_hash, /^[0-9a-f]{64}$/);
});

await test('with CLIENT_HASH_SECRET set, what is stored is keyed by it', async () => {
  const db = makeD1();
  await handleRedeem(attemptFrom('203.0.113.7'), { DB: db, CLIENT_HASH_SECRET: 'secret-one' },
    newLicenceKey);
  const stored = db.query('SELECT client_hash FROM code_attempts')[0].client_hash;
  const req = attemptFrom('203.0.113.7');
  assert.equal(stored, await clientHash({ CLIENT_HASH_SECRET: 'secret-one' }, req));
  assert.notEqual(stored, await clientHash({ CLIENT_HASH_SECRET: 'secret-two' }, req),
    'a different secret gives a different value, so the secret is really used');
  assert.notEqual(stored, await clientHash({}, req), 'and it is not the unkeyed fallback');
});

await test('the rate limit still counts each connection separately', async () => {
  const db = makeD1();
  for (let i = 0; i < 20; i++) await handleRedeem(attemptFrom('198.51.100.1'), { DB: db }, newLicenceKey);
  const limited = await handleRedeem(attemptFrom('198.51.100.1'), { DB: db }, newLicenceKey);
  const other = await handleRedeem(attemptFrom('198.51.100.2'), { DB: db }, newLicenceKey);
  assert.equal(limited.status, 429);
  assert.equal(other.status, 403, 'another connection is refused the code, not rate limited');
});

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
