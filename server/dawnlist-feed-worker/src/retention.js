/**
 * Deleting what this Worker no longer needs, run by the cron trigger in
 * wrangler.jsonc.
 *
 * WHAT GOES, AND WHY THEN
 *   code_attempts   after 2 days. It exists only to rate-limit today's failed
 *                   redemptions, and each row is tied to a connection. Kept any
 *                   longer it is a record of who tried codes, which nothing
 *                   here needs.
 *   webhook_events  after 90 days. It exists so a Paddle retry is recognised
 *                   as one; Paddle stops retrying long before that.
 *   the licence     365 days after the subscription ENDED. The privacy policy
 *   record          (dawnlist.spencerfields.com/privacy.html, "How long things
 *                   are kept") promises the licence record is kept "while the
 *                   subscription is active and for twelve months afterwards".
 *
 * WHEN A LICENCE "ENDED", BY SOURCE. Only an end date this database actually
 * holds counts. Nothing is deleted on a guess, and nothing live is deleted.
 *
 *   Paddle (licences.paddle_subscription_id set). Ended when the subscription's
 *     recorded state is paddle_status 'canceled' with licence_status 'expired'
 *     AND the licence itself is no longer 'active'. Paddle cannot reactivate a
 *     canceled subscription, so that state is final. The end date is
 *     paddle_subscriptions.updated_at — when the Worker recorded the newest
 *     event, which is at or after the cancellation, so it never purges early.
 *     NOT ended, and counted as unknown: a PAUSED subscription (it can resume,
 *     and a resume after the licence was deleted would find nothing to
 *     restore); a refunded licence whose subscription was never reported
 *     canceled; every refunded one-time purchase. The refund's own date is not
 *     stored anywhere.
 *   Apple, Microsoft and code-issued licences. licences.expires_at, which the
 *     store paths write from the store's own expiry and the code path writes
 *     for a trial. It is also what /v1/licence enforces: a licence past its
 *     expires_at is refused whatever its status. NULL with status 'active' is
 *     a live licence (a comp, an owner or administrator code, a Microsoft item
 *     with no end date). NULL or unreadable with any other status — a revoked
 *     code, a store refusal that carried no date — is unknown.
 *
 * WHAT A LICENCE RECORD IS, AND WHAT HAPPENS TO EACH PART
 *   licences                  deleted (status, plan, delivery status and code).
 *   licence_roles             deleted.
 *   apple_transactions        deleted; so is one whose licence row was never
 *   microsoft_transactions    written, once its own expires_at is as old.
 *   paddle_subscriptions      deleted once canceled 365 days ago and no licence
 *   paddle_transactions       still points at the subscription.
 *   redemptions               NOT deleted: the row is what counts a code's
 *                             uses, so deleting it would let a single-use code
 *                             be redeemed again. Its licence_key is replaced by
 *                             'purged-<rowid>', which links to nobody.
 *   codes.note                "who it went to". Cleared once every licence the
 *                             code produced has been purged AND the code can
 *                             produce no more (revoked, expired or used up).
 *   admin_audit               KEPT, with the target redacted — see below.
 *
 * No email address is stored anywhere in this database (a Paddle licence is
 * emailed to Paddle's customer record, fetched at send time), so there is no
 * address column to clear.
 *
 * WHY admin_audit IS KEPT AND NOT PURGED ON THE SAME RULE. It is the record of
 * what an administrator licence did — the only trace a leaked one leaves — and
 * it rate-limits the console. Deleting rows because a CUSTOMER's licence aged
 * out would erase evidence about the administrator, which is a different
 * person and a different purpose. What it holds about the customer is the
 * target of 'licence.resend' and 'apple.comp': the licence key masked to its
 * last four characters. That is redacted to 'purged' when the licence it
 * names is purged, so the row still says what was done and when, and no
 * longer says to whom. A masked target can match more than one key; redacting
 * a row that named a different licence with the same last four loses a hint,
 * never a secret.
 *
 * usage_daily is not purged here because it no longer exists: migration 015
 * drops it, since 2.0 meters nothing and the privacy policy promises the
 * servers hold only the licence record.
 */

const DAY_MS = 24 * 60 * 60 * 1000;

export const CODE_ATTEMPTS_DAYS = 2;
export const WEBHOOK_EVENTS_DAYS = 90;
export const LICENCE_RECORD_DAYS = 365;

/** What maskKey() in codes.js puts before the last four characters. */
const MASK_PREFIX = '\u2026';
/** The admin actions whose target is a masked licence key. */
const LICENCE_TARGETED_ACTIONS = ['licence.resend', 'apple.comp'];

/**
 * webhook_events.received_at is written by datetime('now') as
 * 'YYYY-MM-DD HH:MM:SS'. The cutoff has to be the same shape, because the
 * comparison is on text and an ISO 'T' sorts after the space.
 *
 * The licence dates are NOT all that shape. paddle_subscriptions.updated_at
 * is; expires_at holds ISO strings with 'T', milliseconds and 'Z' (Apple,
 * codes) or whatever Microsoft sent, which may carry an offset. So every one
 * goes through SQLite's datetime() before it is compared. That reduces them
 * all to this shape, and an unreadable value to NULL — a NULL comparison is
 * false, so an unreadable date is kept, never purged.
 */
function sqliteDateTime(date) {
  return date.toISOString().slice(0, 19).replace('T', ' ');
}

/**
 * When a licence ended, as 'YYYY-MM-DD HH:MM:SS', or NULL when this database
 * does not know (or it has not ended). Expects the licence aliased as `l`.
 */
const LICENCE_END = `
  CASE
    WHEN l.paddle_subscription_id IS NOT NULL THEN
      (SELECT datetime(s.updated_at) FROM paddle_subscriptions s
        WHERE s.subscription_id = l.paddle_subscription_id
          AND s.paddle_status = 'canceled'
          AND s.licence_status = 'expired'
          AND l.status <> 'active')
    ELSE datetime(l.expires_at)
  END`;

/** Licence keys whose record is due for deletion. ?1 is the cutoff. */
const PURGEABLE = `SELECT l.licence_key FROM licences l WHERE (${LICENCE_END}) < ?1`;

/**
 * Not live and no end date: a licence this purge will never delete until
 * something records when it ended. Counted, so the number is seen.
 */
const END_UNKNOWN = `
  SELECT COUNT(*) AS n FROM licences l
   WHERE (${LICENCE_END}) IS NULL
     AND NOT (l.status = 'active'
              AND (l.paddle_subscription_id IS NOT NULL OR l.expires_at IS NULL))`;

/** Paddle subscriptions canceled before the cutoff that no licence still uses. */
const ENDED_SUBSCRIPTIONS = `
  SELECT s.subscription_id FROM paddle_subscriptions s
   WHERE s.paddle_status = 'canceled'
     AND s.licence_status = 'expired'
     AND datetime(s.updated_at) < ?1
     AND NOT EXISTS (SELECT 1 FROM licences l
                      WHERE l.paddle_subscription_id = s.subscription_id)`;

export async function purgeExpired(env, now = new Date()) {
  const attemptsBefore = new Date(now.getTime() - CODE_ATTEMPTS_DAYS * DAY_MS)
    .toISOString().slice(0, 10);
  const eventsBefore = sqliteDateTime(new Date(now.getTime() - WEBHOOK_EVENTS_DAYS * DAY_MS));
  const licencesBefore = sqliteDateTime(new Date(now.getTime() - LICENCE_RECORD_DAYS * DAY_MS));
  const nowText = sqliteDateTime(now);
  const actions = LICENCE_TARGETED_ACTIONS.map((a) => `'${a}'`).join(', ');

  // ONE batch, so ONE transaction, and the ORDER matters: every statement that
  // finds rows through PURGEABLE runs before the licences it reads are
  // deleted, and the Paddle subscription rows PURGEABLE joins to go last.
  const statements = [
    ['admin_audit_redacted', env.DB.prepare(
      `UPDATE admin_audit SET target = 'purged'
        WHERE action IN (${actions})
          AND target IN (SELECT ?2 || substr(p.licence_key, -4) FROM (${PURGEABLE}) p)`
    ).bind(licencesBefore, MASK_PREFIX)],
    ['redemptions_detached', env.DB.prepare(
      `UPDATE redemptions SET licence_key = 'purged-' || rowid
        WHERE licence_key IN (${PURGEABLE})`
    ).bind(licencesBefore)],
    ['code_notes_cleared', env.DB.prepare(
      `UPDATE codes SET note = NULL
        WHERE codes.note IS NOT NULL
          AND EXISTS (SELECT 1 FROM redemptions r
                       WHERE r.code = codes.code AND r.licence_key LIKE 'purged-%')
          AND NOT EXISTS (SELECT 1 FROM redemptions r
                            JOIN licences l ON l.licence_key = r.licence_key
                           WHERE r.code = codes.code)
          AND (codes.revoked = 1
               OR datetime(codes.expires_at) < ?1
               OR (SELECT COUNT(*) FROM redemptions r WHERE r.code = codes.code)
                  >= codes.max_uses)`
    ).bind(nowText)],
    ['licence_roles', env.DB.prepare(
      `DELETE FROM licence_roles WHERE licence_key IN (${PURGEABLE})`
    ).bind(licencesBefore)],
    ['apple_transactions', env.DB.prepare(
      `DELETE FROM apple_transactions
        WHERE licence_key IN (${PURGEABLE})
           OR (licence_key NOT IN (SELECT licence_key FROM licences)
               AND datetime(expires_at) < ?1)`
    ).bind(licencesBefore)],
    ['microsoft_transactions', env.DB.prepare(
      `DELETE FROM microsoft_transactions
        WHERE licence_key IN (${PURGEABLE})
           OR (licence_key NOT IN (SELECT licence_key FROM licences)
               AND datetime(expires_at) < ?1)`
    ).bind(licencesBefore)],
    ['licences', env.DB.prepare(
      `DELETE FROM licences WHERE licence_key IN (${PURGEABLE})`
    ).bind(licencesBefore)],
    ['paddle_transactions', env.DB.prepare(
      `DELETE FROM paddle_transactions WHERE subscription_id IN (${ENDED_SUBSCRIPTIONS})`
    ).bind(licencesBefore)],
    ['paddle_subscriptions', env.DB.prepare(
      `DELETE FROM paddle_subscriptions WHERE subscription_id IN (${ENDED_SUBSCRIPTIONS})`
    ).bind(licencesBefore)],
    ['code_attempts', env.DB.prepare(
      'DELETE FROM code_attempts WHERE day < ?1'
    ).bind(attemptsBefore)],
    ['webhook_events', env.DB.prepare(
      'DELETE FROM webhook_events WHERE received_at < ?1'
    ).bind(eventsBefore)],
  ];

  const results = await env.DB.batch([
    ...statements.map(([, stmt]) => stmt),
    env.DB.prepare(END_UNKNOWN),
  ]);

  const purged = {};
  statements.forEach(([name], i) => { purged[name] = results[i].meta?.changes ?? 0; });
  // Counts only — never a key, an id or a date that would say whose record went.
  purged.licences_end_unknown = Number(results[statements.length].results?.[0]?.n ?? 0);
  console.log('retention: purged', purged);
  return purged;
}
