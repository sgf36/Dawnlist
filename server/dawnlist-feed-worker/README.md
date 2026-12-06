# dawnlist-feed-worker

The licensing Worker. It answers `/v1/licence` for the desktop app and does the
bookkeeping behind it: Paddle subscriptions (`/paddle/webhook`), Mac App Store
and Microsoft Store purchases (`/v1/apple`, `/v1/microsoft`,
`/v1/microsoft/ticket`), codes (`/redeem` and the `/admin/*` console), licence
email delivery and a daily retention purge.

The name is history. Until 2.0 this Worker also proxied a paid job search
(`/v1/search`, `/v1/plan`). From 2.0 the app reads postings the user brings —
their own job-alert emails and pasted adverts — so those routes were removed
and now answer 404. The Worker keeps its name because renaming it would change
the workers.dev URL every shipped build has baked in. `DEPLOY-RUNBOOK.md`
section 0 has the 2.0 deploy.

## Tests

```bash
node --test "test/*.test.mjs"
```

No dependencies to install: the tests run on Node 22.5 or later against a real
SQLite engine (`node:sqlite`), not a stub.

## Deploy

### A new database

```bash
npx wrangler d1 create dawnlist
# put the returned database_id into wrangler.jsonc
npx wrangler d1 execute dawnlist --remote --file=./schema.sql
npx wrangler deploy
```

`schema.sql` is the whole schema as it stands after every migration, so a
database created from it needs none of them — applying one would stop at
"duplicate column name". The secrets a working deploy needs are listed in
`DEPLOY-RUNBOOK.md` section 3.

### The existing database — migrations, never schema.sql

**For the live database, follow `DEPLOY-RUNBOOK.md` rather than this section.** Three of its steps are ordered for reasons filename order does not carry: 008 has to be followed immediately by the deploy, 007's backfill has to be re-run after it, and the Apple secrets have to be in place before /v1/apple serves a single request.

Apply each file in `migrations/` that the database has not had, **in filename
order, once each, before deploying the code that needs it**:

```bash
npx wrangler d1 execute dawnlist --remote --file=./migrations/<NNN-name>.sql
```

Two ways to get this wrong, both silent:

- **Running `schema.sql` against it succeeds and changes nothing.** Every table
  already exists, so `CREATE TABLE IF NOT EXISTS` skips it along with every
  column added since. The code then fails at the first query that names one.
- **`wrangler d1 migrations apply` would re-run 001 and 002.** It records what
  it applied in its own table, and 001 and 002 were applied to the live
  database by `d1 execute` on 2026-09-08, so that table has no record of them.

`test/schema.test.mjs` rebuilds the schema the live database was created from,
applies every migration, and fails if the result differs from `schema.sql`.

## Two things that have bitten this pattern before

1. **`wrangler secret put <KEY>` takes the secret's NAME, not its value.**
   Typing the value in the command creates a secret whose *name* is the
   credential and leaves the real one untouched. Type the command literally;
   the value goes at the interactive prompt only. If `wrangler secret list`
   ever shows a name that looks like a credential, it is one — delete it and
   clean the Wrangler logs, which record full command lines.

2. **"Wrangler said success" proves a value was stored, not that it was the
   right one.** Verify behaviour, not the deploy message.

## Plans

A plan is a name — `standard`, `global`, `trial` or `owner` (`src/plans.js`) —
written to `licences.plan` and returned by `/v1/licence`. Until 2.0 each plan
also carried daily posting and refresh caps for the job search; those went with
the search. The cap columns are still on `licences` (nullable, unused by the
Worker) and `usage_daily` is still in the database, kept for the privacy
policy's retention promise; migration 015 says why neither was dropped.

## Paddle notification destination — the events it must send

The webhook acts only on what it is sent. A destination subscribed to
`subscription.created` alone — the state read on 2026-09-11 — issues licences
and does nothing else: cancellations, pauses, refunds and plan changes never
arrive, and a customer who cancelled keeps a working key.

Subscribe the Dawnlist destination
(`https://dawnlist-feed-worker.sgf36.workers.dev/paddle/webhook`) to **all** of
these. Anything else it sends is acknowledged and ignored.

| Event | Needed for | What the Worker does |
|---|---|---|
| `subscription.created` | grant | Issues the licence and emails it — only if a price matches a configured plan |
| `subscription.activated` | grant | Issues if none exists; restores access |
| `transaction.completed` | grant, refund | Issues if none exists (a one-time purchase has no subscription events); records which subscription the payment was for, which is how a refund finds its licence |
| `subscription.updated` | update | A plan change moves the licence's plan; its `status` also carries pauses, cancellations and past-due renewals |
| `subscription.canceled` | cancel | Access ends (`expired`) |
| `subscription.paused` | pause | Access ends (`expired`) |
| `subscription.resumed` | resume | Access restored (`active`) |
| `subscription.past_due` | past_due | Access **continues** while Paddle retries the payment; `past_due` is recorded in `paddle_subscriptions.paddle_status` |
| `subscription.trialing` | trial | Access continues |
| `adjustment.created` | refund, chargeback | An approved **full** refund or any chargeback sets the licence `refunded`; a partial refund changes nothing |
| `adjustment.updated` | refund approval | A refund created awaiting approval takes effect when it is approved |

Why the overlap is deliberate: Paddle does not promise delivery or order. Every
subscription event is applied by its `occurred_at` — an older one arriving late
is recorded as `stale_ignored` and changes nothing — so receiving both
`subscription.canceled` and a `subscription.updated` carrying `canceled` is
harmless, and losing either one is not.

Two statuses no webhook overrides: `suspended` (support's decision) and
`refunded`.

**Proves it:** open the destination and compare its event list with the table.
Then, for each event, send a simulation and read what the Worker did:

```bash
npx wrangler d1 execute dawnlist --remote --command \
  "SELECT event_type, action, received_at FROM webhook_events ORDER BY received_at DESC LIMIT 20"
```

An event type missing from those rows after its simulation was sent is an event
the destination is not subscribed to.

**Licences a customer paid for and may not have received:**
`GET /admin/undelivered` lists every Paddle licence whose email is `failed`
(with a code such as `no_address_lookup_failed_403`) or still `pending`. Send
one again with `POST /admin/resend`, which marks it sent.

## Admin console — what it shows, records and allows

- **No listing prints a licence key.** `/admin/licences` and
  `/admin/undelivered` show the last four characters. A key is the whole
  credential, so a screenshot of the console must not be one. To resend a key,
  read it from D1 and pass it to `POST /admin/resend`.
- **Every handled request writes one row to `admin_audit`:** the action, a
  SHA-256 of the administrator's licence key, the target masked to its last
  four characters, and the time. Never a note, an address or a body.
- **Sixty requests in ten minutes per administrator**, counted from those rows;
  the sixty-first gets `429 too_many_requests`.
- **Failed authentication is capped like failed codes**: twenty a day per
  connection, on the same counter, then `429 too_many_attempts`.

```bash
npx wrangler d1 execute dawnlist --remote --command \
  "SELECT at, action, target FROM admin_audit ORDER BY id DESC LIMIT 50"
```

## Deployed

Live at **https://dawnlist-feed-worker.sgf36.workers.dev** (first deployed
2026-09-06, account `spencer@spencerfields.com`, D1 `dawnlist` =
`8c272845-1e82-4660-ab71-01bef14c897e`, region WEUR).

What a healthy 2.0 deploy answers, verified by behaviour rather than by the
deploy message:

| Request | Expected |
|---|---|
| `GET /health` | 200 `{"ok":true}` |
| `GET /v1/licence`, no auth | 401 `no_licence` |
| `GET /v1/licence`, unknown licence | 403 `unknown_licence` |
| `GET /v1/licence`, active licence | 200, `ok`, `status`, `plan`, `role`, `granted_by_code`, `purchased` |
| `POST /v1/search` (removed in 2.0) | 404 `not_found` |
| `GET /nope` | 404 `not_found` |

Licences are issued by a Paddle purchase, a store purchase or a code minted in
the admin console — never by hand-typed SQL with a key on the command line,
because Wrangler's logs record whole command lines.
