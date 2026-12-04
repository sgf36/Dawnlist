/**
 * The plan catalogue — which plans exist and how a Paddle price maps to one.
 *
 * WHAT A PLAN IS NOW. Until 2.0 a plan carried daily posting and refresh caps
 * for the job search this Worker proxied. That search is gone (2.0 reads
 * postings the user brings), so a plan is now just a NAME: it is written to
 * `licences.plan`, returned by `/v1/licence`, shown in the app, and chosen in
 * the admin console when a code is minted. The names must stay spelt exactly
 * as `app/core/admin.py` PLANS spells them.
 *
 * WHY PRICE IDS COME FROM env, NOT FROM THIS FILE
 * -----------------------------------------------
 * Paddle sandbox and production issue different price ids for the same
 * product. Hardcoding either one means the webhook silently assigns the
 * fallback plan in the other environment — a customer pays for Global and
 * is recorded as Standard, with nothing in the logs saying so. So the ids are
 * configuration and the plans are code.
 */

/**
 * `key` is what goes in `licences.plan` and what the app displays.
 *
 * `priceEnv` names the variable holding the plan's Paddle price ids. A plan
 * with no `priceEnv` (trial, owner) can only be had from a code.
 */
export const PLANS = {
  standard: { key: 'standard', priceEnv: 'PADDLE_PRICE_STANDARD' },
  global:   { key: 'global',   priceEnv: 'PADDLE_PRICE_GLOBAL' },

  /** A 24-hour trial, from a code. See TRIAL_LICENCE_DAYS. */
  trial:    { key: 'trial' },

  /**
   * The developer's own licence. NOT SOLD, and not an upgrade anyone is
   * offered.
   *
   * Spencer must be able to run the shipped application on his own machines
   * without buying it. Every route to that is worse than this one: a build
   * flag would have to be kept out of every released package and would fail
   * open the day someone forgot; a hardcoded key in the client is a key that
   * ships to everyone. A licence row with a distinct plan name is auditable —
   * `SELECT * FROM licences WHERE plan = 'owner'` answers "who is not paying,
   * and why" in one query — and it is revocable like any other.
   */
  owner:    { key: 'owner' },
};

/** The price ids configured for one plan in this environment. */
function priceIds(env, name) {
  return String(env?.[name] || '').split(',').map((s) => s.trim()).filter(Boolean);
}

/** What an unrecognised or absent plan falls back to. */
export const FALLBACK_PLAN = 'standard';

const DAY_MS = 24 * 60 * 60 * 1000;

/**
 * How long a trial licence works after it is issued. One day: enough to see
 * the product work, short enough that farming codes is not worth the effort.
 */
export const TRIAL_LICENCE_DAYS = 1;

/**
 * How long a code minted in /admin stays redeemable when no expiry is given.
 * An unredeemed code is a credential sitting in somebody's inbox; one that
 * lapses on its own is one fewer to remember to revoke.
 */
export const CODE_DEFAULT_DAYS = 30;

/**
 * When a licence issued now stops working, or null for never.
 *
 * Only trial licences end. A trial-plan code minted for an ADMINISTRATOR is the
 * exception, because minting defaults to the trial plan and an administrator
 * whose licence lapsed after a fortnight would lose the console with nothing on
 * screen to say why.
 */
export function licenceExpiry(planKey, role, now = Date.now()) {
  if (planKey !== 'trial' || role === 'admin') return null;
  return new Date(now + TRIAL_LICENCE_DAYS * DAY_MS).toISOString();
}

/**
 * When a code minted now stops being redeemable, if the minter gave no expiry.
 * Administrator codes and codes for the owner plan never lapse: they are how
 * the console and the developer's own machines keep working.
 */
export function defaultCodeExpiry(role, planKey, now = Date.now()) {
  if (role === 'admin' || planKey === 'owner') return null;
  return new Date(now + CODE_DEFAULT_DAYS * DAY_MS).toISOString();
}

/**
 * Whether a stored expiry has passed. An expiry that cannot be read counts as
 * passed: a value someone wrote by hand and got wrong should lock a licence,
 * not quietly make it permanent.
 */
export function hasExpired(expiresAt, now = Date.now()) {
  if (expiresAt === null || expiresAt === undefined || expiresAt === '') return false;
  const ends = Date.parse(expiresAt);
  return Number.isNaN(ends) || ends <= now;
}

/**
 * Which plan a Paddle price id maps to.
 *
 * Configured as `PADDLE_PRICE_STANDARD` and `PADDLE_PRICE_GLOBAL`. Each may
 * hold several comma-separated ids, because a single plan legitimately has
 * more than one price: monthly and annual, and one per currency where Paddle
 * issues separate ids.
 *
 * Returns null when nothing matches, so the caller can decide — and log —
 * rather than having a default silently chosen here.
 */
export function planForPriceId(env, priceId) {
  if (!priceId) return null;
  for (const plan of Object.values(PLANS)) {
    if (plan.priceEnv && priceIds(env, plan.priceEnv).includes(priceId)) return plan.key;
  }
  return null;
}

/**
 * The plan a Paddle event bought, and how confident we are.
 *
 * Returns `{ plan, matched }`. `matched: false` means no price id in the
 * event matched anything configured, and the caller is getting the fallback.
 * That distinction is the point: silently defaulting is how a Global customer
 * ends up recorded as Standard with nothing anywhere recording that it happened.
 */
export function planForEvent(env, event) {
  const items = event?.data?.items || [];
  for (const item of items) {
    const priceId = item?.price?.id || item?.price_id;
    const plan = planForPriceId(env, priceId);
    if (plan) return { plan, matched: true, priceId };
  }
  return { plan: FALLBACK_PLAN, matched: false, priceId: null };
}

/** The plan to write to D1 for a plan key. Unknown plans get the fallback. */
export function planKeyFor(planKey) {
  return (PLANS[planKey] || PLANS[FALLBACK_PLAN]).key;
}
