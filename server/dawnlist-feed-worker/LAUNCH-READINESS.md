# Launch readiness — the licensing Worker

**Rewritten for 2.0.** Until 2.0 this file was about buying API credit for the
job search this Worker proxied: which credit pool, which tier, and when the
per-credit price stopped beating bulk delivery. 2.0 removed that search — the
app now reads postings the user brings (their own job-alert emails, pasted
adverts) — so nothing here is bought per posting any more, and that reasoning
is gone with it. What is left is the Worker's licensing configuration.

> **The ordered owner checklist lives in `LAUNCH-RUNBOOK.md` at the repository
> root**, because launch is not only a Worker deployment — it is also store
> submissions, signed packages and a website obligation. The 2.0 deploy itself
> is `DEPLOY-RUNBOOK.md` section 0. This file keeps the *reasoning* behind the
> Worker's configuration, which neither runbook repeats.

---

## Plans and Paddle prices

A plan is a name (`src/plans.js`): `standard` and `global` can be bought,
`trial` and `owner` only come from a code. The name is what `/v1/licence`
returns and the app shows.

Price ids are **not secrets** — they are plain vars in `wrangler.jsonc`, so a
misconfiguration is visible:

```
PADDLE_PRICE_STANDARD = pri_...,pri_...     # monthly, annual, per currency
PADDLE_PRICE_GLOBAL   = pri_...             # deliberately unset: not on sale
```

Sandbox and production issue **different ids for the same product**. A purchase
whose price id matches nothing issues **no licence**: the webhook answers 200
with `action: unmatched_product` and logs the price id. The customer has paid and
holds nothing until the id is configured and a code is minted for them in
`/admin`. (Until 2026-09-11 it fell back to Standard and set
`plan_unmatched = 1`; that handed a working key to anyone buying a price this
Worker does not sell.)

## Secrets

`wrangler secret put` takes the secret's **NAME**. The value goes at the
interactive prompt only — typing it into the command creates a secret whose
*name* is your credential and leaves the real one unset, and Wrangler's logs
record full command lines. `DEPLOY-RUNBOOK.md` section 3 lists every secret the
Worker reads.

**Delete credentials for capabilities that were removed.** A credential kept for
something deliberately taken out is pure exposure:

- `ANTHROPIC_API_KEY` belonged to an inference proxy built and removed on
  2026-09-06, because proxying job descriptions plus the fit brief and
  factsheet would make Spencer a processor of every buyer's career record.
  `npx wrangler secret delete ANTHROPIC_API_KEY`
- The job-search credential is retired by `DEPLOY-RUNBOOK.md` section 0.

## Verify the plan mapping

"Wrangler said success" proves a value was stored, not that it was the right
one:

- Replay a `subscription.created` for the Standard price and confirm the new
  licence row has `plan = 'standard'`, and that `GET /v1/licence` with that key
  answers `"plan":"standard"`.
- `SELECT licence_key FROM licences WHERE plan_unmatched = 1;` should be empty.
  Nothing sets it any more; a row there predates 2026-09-11 and is a customer
  who may be on the wrong plan.
- Search the Worker logs for `price matched no plan`. Every line is a purchase
  that issued nothing, with the price id that needs configuring.

---

## Still blocked, and by whom

| Item | Owner | State |
|---|---|---|
| Partner Center **package identity** | — | **DONE.** `SFields.DawnlistJobSearch`, confirmed live 2026-09-08 |
| macOS build | — | **DONE.** Built, signed and notarised in CI, 2026-09-08 |
| WACK — needs an elevated shell | Spencer | `pwsh -File packaging\run_wack.ps1`, Run as administrator |
| Windows signing — Entra federated credential | Spencer | The three secrets and the variable are set; the credential subject `repo:sgf36/Dawnlist:ref:refs/heads/master` is missing |
| Paddle product and price id | Spencer | One price: $79/month |

The package identity is the irreversible one. A displayed name can change after
publish; the identity cannot, and getting it wrong means the app can only be
replaced, never updated.
