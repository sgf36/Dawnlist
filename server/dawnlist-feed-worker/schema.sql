-- Dawnlist licensing Worker (dawnlist-feed-worker) — D1 schema, for a FRESH
-- database only.
--
-- Licences, codes, store transactions and counts; it never holds job
-- descriptions, CVs, personal text, or anything else that would make the store
-- privacy labels a lie.
--
-- FRESH INSTALL vs EXISTING DATABASE. This file is the whole schema as it
-- stands after every file in migrations/, and it is safe to run twice: every
-- statement is IF NOT EXISTS or ON CONFLICT. That same property makes it USELESS
-- on a database that already exists — `CREATE TABLE IF NOT EXISTS` skips a
-- table that is there and silently adds none of its newer columns. An existing
-- database moves forward by applying the migrations it has not had, in order,
-- once each. test/schema.test.mjs rebuilds the schema the live database was
-- created from, applies every migration, and fails if the result differs from
-- this file.
--
-- It used to end in ALTER TABLE statements. Those failed with "duplicate column
-- name" on any second run and stopped the file there, and two of them repeated
-- migration 001, so the file could be run neither fresh-then-migrated nor twice.

CREATE TABLE IF NOT EXISTS licences (
    licence_key          TEXT PRIMARY KEY,
    tier                 TEXT NOT NULL CHECK (tier IN ('managed','byo','trial')),
    status               TEXT NOT NULL DEFAULT 'active'
                         CHECK (status IN ('active','expired','refunded','suspended')),
    paddle_subscription_id TEXT,
    -- Per-licence caps for the search 2.0 removed. Nothing in the Worker reads
    -- or writes them any more; kept because dropping a column is irreversible
    -- and a nullable one costs nothing (see migration 015).
    max_postings_per_day  INTEGER,
    max_refreshes_per_day INTEGER,
    max_saved_queries     INTEGER,
    created_at           TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at           TEXT,
    -- Which plan the licence is on, as /v1/licence returns it, so support can
    -- answer "what am I paying for?" in one query.
    --
    -- Nullable deliberately: licences issued before plans existed have no
    -- answer, and inventing 'standard' for them would assert something nobody
    -- verified.
    plan                 TEXT,
    -- Set when a Paddle event's price id matched nothing configured, so the
    -- licence took the fallback plan. A row with this set is a customer who may
    -- be on the wrong plan, and it is the only way to find them later — the
    -- webhook logs counts, not payloads, so the event itself is gone.
    plan_unmatched       INTEGER NOT NULL DEFAULT 0,
    -- Whether the licence email went out: 'pending' from issue until delivery
    -- finishes, then 'sent', 'failed' or 'skipped'. NULL for licences that are
    -- never emailed (code-issued) or that predate this. A 'pending' that stays
    -- pending is a delivery the Worker was stopped part-way through, which is
    -- why GET /admin/undelivered lists it alongside 'failed'.
    delivery_status      TEXT,
    -- Why it failed, as a code ('no_address_lookup_failed_404',
    -- 'send_validation_error'). Never an address or a message.
    delivery_error_code  TEXT
);

-- One licence per Paddle subscription. Two events for one purchase once each
-- found no licence and each minted one; this makes the database refuse the
-- second. NULLs are distinct, so code-minted licences are unaffected.
CREATE UNIQUE INDEX IF NOT EXISTS licences_by_subscription
    ON licences (paddle_subscription_id);

-- Managed inference was metered in tokens here until the inference proxy was
-- removed on 2026-09-06. Databases created before then still carry
-- usage_daily.input_tokens, usage_daily.output_tokens and
-- licences.max_tokens_per_day; nothing reads or writes them, and a fresh
-- install does not create them.

-- usage_daily (per-licence daily counts) was dropped by migration 015: 2.0
-- meters nothing, and the privacy policy says the servers hold only the
-- licence record.

-- `providers` (the search kill switch and failover order) was dropped by
-- migration 015 when 2.0 removed the search it governed.

-- Webhook idempotency. Paddle retries on any non-2xx, and a retry that issues a
-- SECOND licence for one payment is worse than a missed one: the customer holds
-- two keys, the usage meter is split across them, and nothing looks wrong from
-- either side.
CREATE TABLE IF NOT EXISTS webhook_events (
    event_id    TEXT PRIMARY KEY,
    event_type  TEXT NOT NULL,
    action      TEXT NOT NULL,
    received_at TEXT NOT NULL
);

-- The newest thing Paddle has said about each subscription, and when. Paddle
-- does not deliver in order and retries reorder freely, so an older "canceled"
-- could arrive after a newer "resumed" and switch off a paying customer. An
-- event is applied only if it is at least as new as last_event_at, and a
-- licence's status is copied from licence_status, so a grant that arrives
-- after a newer cancellation still honours it.
--
-- paddle_status is Paddle's own word — 'past_due' is recorded here while access
-- continues — and licence_status is what it means for access.
CREATE TABLE IF NOT EXISTS paddle_subscriptions (
    subscription_id TEXT PRIMARY KEY,
    last_event_at   TEXT,
    paddle_status   TEXT,
    licence_status  TEXT,
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Which subscription each completed payment was for. A refund or chargeback
-- names the transaction it reverses and only sometimes the subscription, so
-- this is how the webhook finds the licence a refund has to end. A one-time
-- purchase records its own transaction id, which is what its licence is keyed
-- by.
CREATE TABLE IF NOT EXISTS paddle_transactions (
    transaction_id  TEXT PRIMARY KEY,
    subscription_id TEXT NOT NULL,
    recorded_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ---------------------------------------------------------------------------
-- Override codes and the admin console.
--
-- Design carried over from the Wren comp-codes Worker, including its two
-- load-bearing decisions:
--
--  1. There is deliberately NO `uses` counter on `codes`. A counter is a second
--     source of truth that drifts the first time an increment succeeds and the
--     matching insert does not, and it turns "is this code spent?" into a
--     question with two possible answers. Usage is counted from `redemptions`,
--     which is the only place a redemption is recorded, so the two cannot
--     disagree.
--
--  2. The `role` column here — NOT a claim inside the issued licence — decides
--     what the server will do. The licence says what the app should show; the
--     table says what the server permits. Keeping the decision here is what
--     makes withdrawing an administrator take effect immediately, on a machine
--     already holding a perfectly valid licence.
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS codes (
    code       TEXT PRIMARY KEY,
    note       TEXT,                          -- who it went to, in plain words
    -- 1 for a normal comp code. The STORE REVIEW code is deliberately NOT
    -- single-use: a reviewer may test on several machines, or re-test after a
    -- rejection, and a spent code turns that into a failed review.
    max_uses   INTEGER NOT NULL DEFAULT 1,
    revoked    INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    expires_at TEXT,                          -- NULL means never
    -- A ladder, not a set: 'admin' presumes 'managed', which presumes 'byo'.
    role       TEXT NOT NULL DEFAULT 'byo'
               CHECK (role IN ('byo', 'managed', 'admin')),
    -- The plan a redeemed licence receives. Without it every redeemed code took
    -- the Worker's full default, so a trial could not be told from a purchase.
    plan       TEXT,
    -- The code as normalise() in src/codes.js reduces it: upper case, letters
    -- and digits only. Redemption reads by this, through the index below;
    -- matching formatting in JavaScript meant reading every code on every
    -- attempt, on a route anybody can call.
    code_normalised TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS codes_by_normalised ON codes (code_normalised);

CREATE TABLE IF NOT EXISTS redemptions (
    code        TEXT NOT NULL,
    licence_key TEXT NOT NULL,
    redeemed_at TEXT NOT NULL,
    PRIMARY KEY (code, licence_key)
);
CREATE INDEX IF NOT EXISTS redemptions_by_code ON redemptions (code);

-- Failed attempts, for rate limiting. Codes carry enough entropy that guessing
-- is not a real threat, but an unbounded endpoint that answers yes or no is
-- still worth a lid.
--
-- client_hash is a keyed hash of the connecting address, never the address,
-- and rows are deleted after two days (src/retention.js): the table only has
-- to tell one connection from another today.
CREATE TABLE IF NOT EXISTS code_attempts (
    client_hash TEXT NOT NULL,
    day         TEXT NOT NULL,
    failures    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (client_hash, day)
);

-- Which licence, if any, came from an override code, and with what role. This
-- is what the admin endpoints re-read on every request.
CREATE TABLE IF NOT EXISTS licence_roles (
    licence_key TEXT PRIMARY KEY,
    role        TEXT NOT NULL,
    from_code   TEXT
);

-- What the admin console was used to do. The console can mint and revoke codes
-- and resend licence keys, and a leaked administrator licence used to leave no
-- trace. One row per handled request: the action, a SHA-256 of the
-- administrator's licence key (never the key), the target masked to its last
-- four characters, and the time — no notes, addresses or bodies. The same rows
-- bound how many requests one administrator may make in ten minutes.
CREATE TABLE IF NOT EXISTS admin_audit (
    id         INTEGER PRIMARY KEY,
    at         TEXT NOT NULL DEFAULT (datetime('now')),
    action     TEXT NOT NULL,
    actor_hash TEXT NOT NULL,
    target     TEXT
);
CREATE INDEX IF NOT EXISTS admin_audit_by_actor ON admin_audit (actor_hash, at);

-- Mac App Store purchases (migration 010). One Apple original transaction id
-- maps to exactly one licence and one licence to exactly one purchase; the
-- migration says why this is a table and why it has no foreign key.
CREATE TABLE IF NOT EXISTS apple_transactions (
    original_transaction_id TEXT PRIMARY KEY,
    licence_key             TEXT NOT NULL UNIQUE,
    environment             TEXT,
    status                  TEXT NOT NULL,
    expires_at              TEXT,
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL,
    -- Comp access (migration 012). offer_identifier is read from the
    -- transaction Apple SIGNED and names the offer the subscription began
    -- with; comp is an administrator deliberate act. Both are required before
    -- /v1/apple keeps answering past Apple free period, so a paying customer
    -- whose subscription lapsed can never qualify. offer_type is recorded and
    -- nothing depends on it: its value for an offer-code redemption is
    -- unconfirmed, and a guard resting on a guess is not a guard.
    offer_identifier        TEXT,
    offer_type              INTEGER,
    comp                    INTEGER NOT NULL DEFAULT 0
);

-- Mac App Store offer codes (migration 011). Minted in App Store Connect on a
-- machine holding the Apple key and uploaded here as strings only — the
-- migration says why that separation is not negotiable. There is deliberately
-- no per-code "redeemed" column; redemptions are counted per batch, because a
-- transaction names the OFFER and never the individual code.
CREATE TABLE IF NOT EXISTS apple_offer_codes (
    code        TEXT PRIMARY KEY,
    batch       TEXT NOT NULL,
    added_at    TEXT NOT NULL DEFAULT (datetime('now')),
    assigned_to TEXT,
    assigned_at TEXT,
    note        TEXT,
    void        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS apple_offer_codes_free
    ON apple_offer_codes (void, assigned_at, added_at);

CREATE TABLE IF NOT EXISTS apple_offer_batches (
    batch       TEXT PRIMARY KEY,
    offer_id    TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    redemptions INTEGER NOT NULL DEFAULT 0
);

-- Microsoft Store subscriptions (migration 013). A SEPARATE table from
-- apple_transactions because the two stores identify a purchase differently
-- and share no key that means the same thing in both. The LICENCE is the
-- shared part: everything downstream never learns which store paid, which is
-- what makes returning to Paddle a build variant rather than a migration.
CREATE TABLE IF NOT EXISTS microsoft_transactions (
    user_id     TEXT PRIMARY KEY,
    licence_key TEXT NOT NULL UNIQUE,
    product_id  TEXT,
    status      TEXT NOT NULL,
    expires_at  TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
