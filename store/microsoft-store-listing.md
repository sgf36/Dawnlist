# Microsoft Store listing — Dawnlist — Job Search

> **2.0 (2026-12-04):** the copy that ships is `store/listing/<lc>.json`, not this
> file. The price is now $9.99 / £9.99 a month (was $79), and Dawnlist supplies
> no job feed. Prices and feed wording below are history.

Paste-ready copy for Partner Center. British English throughout, no Oxford
commas, no abbreviations, and the title takes no full stop.

**Every claim here is about the product, not about Spencer.** Nothing on this
page asserts anything from the background factsheet, because a store listing is
not outreach and does not need to.

**LinkedIn is not named anywhere, deliberately.** The product contains no
LinkedIn code and the marketing must not imply otherwise.

---

## Identity

| Field | Value |
|---|---|
| Product name | **Dawnlist Job Search** — the RESERVED name, no em dash. `Dawnlist — Job Search` is not reserved and was rejected at package upload on 2026-09-08. To use the em-dash form publicly, reserve it first under Product management > Manage app names. |
| Package identity | `SFields.DawnlistJobSearch` — **confirmed against Partner Center 2026-09-08** |
| Category | Productivity |
| Subcategory | Personal finance & productivity → Productivity |
| Pricing | **Subscription, $79/month, sold through Paddle on BOTH Windows channels** — the Store build and the direct download take the same licence key. There is NO Store subscription add-on; see line ~343, which has always said so. Microsoft permits third-party commerce and takes 0%, subject to the Partner Center declaration. **Bring-your-own-key:** the buyer supplies an Anthropic API key and is billed by Anthropic directly. |

---

## Partner Center identity — RESOLVED 2026-09-08

Both problems found on 2026-09-08 are fixed and verified.

**The product name** was `SFields.Dawnlist` — a package-identity string sitting
in the field customers read. It is now **Dawnlist Job Search**.

**The package identity was wrong in the manifest**, and this is the one that
mattered. The manifest carried `SFields.Dawnlist`; Partner Center had assigned
`SFields.DawnlistJobSearch`. The Store assigns the identity — it is not the
display name with the spaces removed, and it is not predictable. A mismatch
fails **ingestion** rather than certification, so it surfaces after upload and
reads as an unrelated error.

Read live from Product management → Product identity, Store ID `9PF25H395BB8`:

| Manifest element | Value |
|---|---|
| `Package/Identity/Name` | `SFields.DawnlistJobSearch` |
| `Package/Identity/Publisher` | `CN=A7D4B6C0-27D4-4F66-82EB-82F5DD466788` |
| `Package/Properties/PublisherDisplayName` | `SFields` |

Derived, and deliberately **not** declared in the manifest:

| | |
|---|---|
| Package Family Name | `SFields.DawnlistJobSearch_qhnp6qavahs3g` |
| Store ID | `9PF25H395BB8` |
| Listing URL once live | `https://apps.microsoft.com/detail/9PF25H395BB8` |

`packaging/msix/AppxManifest.xml` was corrected and the package repacked. All
three values were then read back **out of the packed MSIX** rather than out of
the source manifest, because the manifest is copied in at pack time and that is
where a stale package would hide.

**Do not change any of the three.** The identity establishes the package family
and is the key the Store uses to recognise an update. Wrong after publication
means the app can only be replaced, never updated.

---

## Short description
*(Max 200 characters. Used in search results and tiles.)*

> Reads the world's job feeds every morning, judges every posting against a fit brief it builds with you, and writes your follow-up emails as drafts. It never sends anything — you do.

*(190 characters.)*

---

## Description
*(Max 10,000 characters. Plain text; Partner Center strips most markup.)*

```
Dawnlist is a subscription. While it is running it reads job feeds for you
every day, and that reading costs money every day — so it is priced the way it
costs. There is nothing held back from subscribers and no second payment
inside the app.

BEFORE YOU BUY: Dawnlist uses your own Anthropic API key to read job postings
and draft messages. You will need one, and Anthropic bills you directly for
what Dawnlist reads — typically a few pounds a month at normal use. Creating a
key takes a couple of minutes at console.anthropic.com. Dawnlist takes no cut
and adds no markup. If you would rather not hold an API key, this app is not
for you.

Dawnlist reads the world's job feeds every morning, judges every posting against
a fit brief it builds with you, and hands you a ranked shortlist before you have
finished your coffee.

It never sends anything. Every message it writes is a draft you open and send
from your own mail app. That is a deliberate boundary, not a limitation: you
stay the person who decides what goes out under your name.


WHAT IT DOES

A shortlist every morning
Dawnlist sweeps job feeds, removes what you have already seen or already
turned down, and reads what is left. You get a ranked shortlist
with reasons — and, unusually, the rejections are visible too, each with the
reason it was set aside. Nothing disappears quietly.

It shows its working
Every run shows the whole funnel: how many postings were swept, deduplicated,
filtered, screened and assessed. A count is never shown without what it
excludes, so you can always see how a shortlist of four came from a sweep of a
thousand.

It learns your judgement, not just your keywords
Before the first run, Dawnlist shows you ten live postings and its verdict on
each. Where you disagree, you tell it what sentence would have got it right, and
that sentence goes into your brief. Every correction afterwards does the same.
This is the part that makes it yours rather than generic.

A tracker that reflects reality
Every company you pursue, with its stage, an evidence log of what was actually
sent, and what is due next. Follow-up dates are computed from the touches you
have actually recorded — never from a stale field — and never land on a Monday
or a Friday.

Drafts in your voice, in your language
Dawnlist writes follow-ups in the register you actually use, learned from your
own sent messages that you add yourself. It works in fifty languages. And every
factual claim comes from a background factsheet built from your own CVs; where
the evidence does not support a claim, it leaves a visible gap rather than
inventing something.


WHAT IT DOES NOT DO

It does not send. There is no sending code in the app at all.
It does not read your mailbox. No passwords, no inbox access, nothing to connect.
It does not apply on your behalf, or fill in forms, or message anyone for you.
It does not scrape job boards.

If you want an app that fires off a hundred applications while you sleep, this
is not it. Dawnlist is for people who want fewer, better-judged approaches, and
who intend to stand behind every one.


HOW YOUR DATA IS HANDLED

Your CVs, your brief and your tracker live on your own machine.

Job descriptions and your fit brief are sent to Anthropic's API to be assessed,
under YOUR OWN API key — so that traffic is between you and Anthropic, and
Dawnlist is not a party to it. Job searches go through Dawnlist's feed service,
which records usage counts and never content.

Full detail is in the privacy policy.


GETTING STARTED

Setting up takes about half an hour: add your CVs, answer some questions about
what you are looking for, then correct Dawnlist on ten real postings. After
that it runs every morning.


WHAT YOU PAY FOR

One subscription, and the whole app. Nothing is locked behind a second payment
and no feature is held back.

The job feed is included. Searching costs real money every day Dawnlist runs,
and that is what the subscription pays for.

The reading and drafting are separate, and you pay Anthropic directly on your
own API key. At ordinary use that is usually a pound or two a month. You hold
the key, you see the usage, and you can revoke it at any moment. Dawnlist never
sees that bill and takes no share of it.

Why your own key rather than ours: your CVs, your fit brief and the job
descriptions Dawnlist reads are your employment history. Sending them through
our infrastructure would make us the custodian of your career record. Your key
means that traffic is between you and Anthropic, and we are not part of it.
```

---

## Features
*(Partner Center takes up to 20 short bullets.)*

1. A ranked shortlist every morning, with the reasons stated
2. Rejections stay visible, each with why it was set aside
3. The full funnel on screen — swept, deduplicated, filtered, screened, assessed
4. Learns your judgement from corrections, not just keywords
5. Reads job feeds, not scraped pages
6. Add job-alert emails yourself for anything the feeds miss
7. Tracks every company you pursue, with an evidence log
8. Follow-up dates computed from what was actually sent
9. Never schedules a message for a Monday or a Friday
10. Writes follow-ups as drafts in your own register
11. Fifty languages, including right-to-left
12. Claims come from your own CVs, and gaps are shown rather than filled
13. Never sends anything — you send it yourself
14. No mailbox access and no passwords to hand over
15. Your CVs and tracker stay on your machine
16. One subscription, the whole app — the job feed is included
17. Uses your own Anthropic key — you hold it, you see the usage

---

## Search terms
*(Max 7, 30 characters each. Not shown to users.)*

```
job search
job tracker
job applications
career search
job alerts
application tracker
job hunt
```

---

## Screenshots

Minimum one, up to ten. **PNG, 1366 × 768 or larger.** That minimum is the only
dimension rule the Store documents for desktop screenshots — it imposes no
aspect ratio. Take them from the real app, not a mockup — and open every one at
full size before uploading. A passing export proves the file was written,
nothing more.

| # | File | Caption |
|---|---|---|
| 1 | `01-shortlist.png` | Your shortlist, with the reasons — and the rejections still visible |
| 2 | `02-needs-review.png` | When a rule reaches too far, it tells you |
| 3 | `03-board.png` | Every role you are pursuing, and what is due next |
| 4 | `04-understood.png` | It reads your CVs and shows you what it understood |
| 5 | `05-calibration.png` | It learns your judgement before it runs |
| 6 | `06-rules.png` | Screening you control, and it refuses a rule that would hide a real role |

`tools/render_store.py` produces all six in one pass, into `store/screenshots/`
at **2135×1200**, comfortably above the 1366×768 minimum. Captions are
repeated in `store/screenshots/CAPTIONS.md` so the upload order is unambiguous.

An earlier version of this line called that size 16:9. It is 1.779 against
16:9's 1.778 — close, but the claim was wrong and nothing required it to be
true, so it is gone rather than rounded.

**There is deliberately no screenshot of a draft**, though an earlier version of
this table promised one. Drafts are `.eml` files opened in the user's own mail
client, so there is no Dawnlist screen to photograph — and the instruction above
says take them from the real app. A mockup would have advertised a screen that
does not exist.

`review-window-ar.png` is proof that right-to-left mirrors the whole window —
it is not a listing asset, and the listing is en-GB.

---

## Age rating

The questionnaire is short for this one. Every answer is "no": no user-generated
content shared with others, no in-app purchases of chance, no violence, no
profanity, no data shared with third parties for advertising.

Answer the data question honestly: **personal information is collected and
transmitted** — CVs and job preferences go to the assessment API. It does not
raise the rating, and answering it wrongly is a compliance problem rather than
a rating one.

---

## Privacy policy

Required, and the URL must be live before submission. It must state plainly:

- what leaves the machine (job descriptions, the fit brief, the factsheet — to
  Anthropic's API for assessment; search terms — to the feed service);
- what does not (CVs, the tracker, drafts, decisions — all local);
- what is retained (the feed service records usage counts, never content — and
  the Worker must actually behave that way);
- that no data is sold, and none is used for advertising;
- how to export and delete everything.

**LIVE at `https://dawnlist.spencerfields.com/privacy.html`** (published 2026-09-07,
verified by read-back over HTTPS). Paste that exact URL into Partner Center's Privacy
policy URL field.

The extensionless `/privacy` returns 404 and is NOT used: adding an `.htaccess` rewrite
for it would replace whatever server config is already on the host, site-wide, and no
store requires a particular URL shape. Do not "tidy" this without checking what is
already there.

---

## Claims audit

Every line above was checked against what the app actually does, on
2026-09-07. Two were not true when checked and are fixed in code rather than
softened in copy: "add job-alert emails yourself" had no route into the app,
and "shows you ten live postings" could not happen because the calibration
sample was a placeholder.

**"195 countries" is removed** and not replaced with another number. It came
from a provider's marketing, the feed tier is not bought, and the licensing
answer that decides between an API and a self-hosted index has not landed — so
any figure stated now is a guess about somebody else's product. Put a number
back only when the contract supports it.

**Three cost claims were removed on 2026-09-08**, having been checked against
the measurement rather than against each other. The listing had said "roughly
two pounds a month for the reading and about one for the drafting, plus a
one-off two to four pounds when you first set up your factsheet".

- The **reading** figure was high. Measured is **$1.56/month** — about £1.20 —
  at ~75 postings a day on Haiku 4.5, which is what `ASSESSMENT_MODEL` actually
  sets. (`dawnlist-credit-cap-assessment.md` §2.2.)
- The **drafting** split is not separately measured anywhere, so the "about one
  [pound]" was a guess presented beside a measurement.
- The **one-off two to four pounds** for factsheet setup has **no basis that
  could be found at all**.

Replaced with "usually a pound or two a month", which survives the thing that
would otherwise date it: the figure is **model-dependent by a factor of five**.
Moving `ASSESSMENT_MODEL` from Haiku to Sonnet or Opus turns £1.20 into £2.40
or £6, and a precise number on a store page would then be wrong with nobody
noticing.

One claim to keep an eye on: *"learned from your own sent messages that you add
yourself"*. True — Dawnlist reads `.eml`, `.txt` and `.md` files from the voice
folder beside the database, and `--doctor` prints the path — but there is no
drag-and-drop for it, so in practice only a user who goes looking will find it.
Honest as written; thin as an experience.

---

## RESOLVED — how a Store customer reaches the feed

**Resolved 2026-09-08 by a decision, not by code: Dawnlist is listed in the
Microsoft Store as a FREE install, and the subscription is bought on the
website through Paddle.** There is no Store subscription add-on, so there is no
Store entitlement to exchange, and the licence a Store customer holds is the
same licence a direct-download customer holds — issued by Paddle at purchase,
pasted into Settings, metered per licence by the Worker.

That is expressly permitted. Microsoft allows third-party commerce and takes
**0%** on it. Two obligations come with it and both are satisfied:

1. The commerce provider must be identified, the user authenticated, and
   confirmation taken at the time of the transaction. The app does not transact
   at all — this happens at the website checkout, where Paddle is the merchant
   of record.
2. **The third-party-purchase box must be ticked in Partner Center.** Using
   third-party commerce without declaring it is the compliance failure; the
   commerce itself is fine. This is on the submission checklist.

It also means the Settings licence panel must stay visible on `store` builds,
which it is (`shows_licence = build != "mas"`). Hiding it there would leave a
Store customer holding a key with nowhere to put it.

**The alternative was to build the Store add-on path**, and it is written up
below because it may be the right answer later — a Store customer who cannot
buy inside the Store is a conversion cost. It is not the right answer now: it
needs a `StoreContext` exchange that does not exist, and it would hand
Microsoft a revenue share the third-party route does not.

**One thing this does add to the submission**: a reviewer installing a free app
that then asks for a licence key sees a product that does nothing. Mint an
override code on the `trial` plan and put it in the submission notes with a
one-line instruction. That is what override codes are for, and a reviewer who
cannot run the app is a rejection.

---

### The problem this decision answers, kept for the record

Found 2026-09-08 by simulating a store customer's first run.

`entitlement.require` treats a store build as **entitled by possession**: the
storefront does not hand the binary to someone who has not bought it, so there
is no receipt to check. That reasoning is sound for a **one-time purchase** and
does not survive the move to a subscription, because the job feed is metered
**per licence, server-side**. Possession gives the app nothing to meter against.

Simulated result — the customer pays, passes the gate, and cannot run:

```
entitlement gate: entitled=True  source='store'  reason='purchased through the Microsoft Store'
provider:         FAILS -> No feed credential found...
```

Worse, the old message told them to enter a licence key they were never issued,
or to put a provider key in their keyring — advice for a product they did not
buy. That wording is fixed and the failure now names itself as a fault rather
than as something the customer did wrong, but **an honest error message is not
a working product.**

**What selling INSIDE the Store would take**, if that is ever wanted:

1. Create a **recurring subscription add-on** in Partner Center for $79/month.
2. Have the app read the Store entitlement (`StoreContext.GetAppLicenseAsync`
   or the equivalent) and exchange a valid subscription for a Dawnlist licence
   key from the Worker, storing it exactly where the direct build stores one.
   The `winrt` packages are already collected by `build_exe.spec` for this.
3. Then `build_provider` needs no change at all: it already prefers a licence
   over everything else, and a store build holding one uses the managed feed
   like any other. That path is tested.

None of that is needed to ship. It is worth doing only if the Store turns out
to be a real acquisition channel and the checkout hand-off is measurably losing
buyers — which is a thing to find out, not to assume.

---

## Before submitting

Done and verified on 2026-09-07, against the artefact rather than the build log:

- [x] Store variant set and **bundled** — `dist/Dawnlist.msix` contains exactly
      one variant flag, `store_build.flag`, read straight out of the package
- [x] 50 of 50 locale catalogues in the package
- [x] All six manifest-referenced assets present in `Assets/`
- [x] The built exe's `--doctor` reports `frozen`, `build variant: store`,
      `catalogues: 50 of 50`, `entitlement: store`
- [x] Privacy policy live at `https://dawnlist.spencerfields.com/privacy.html`
      (HTTP 200, and linked from the site footer)
- [x] Trademark first-pass clean

Still open, and each needs Spencer:

- [x] **Package identity confirmed against Partner Center, 2026-09-08.** It was
      reserved as `SFields.DawnlistJobSearch`, not the `SFields.Dawnlist` the
      manifest carried; the manifest is corrected and the MSIX has been rebuilt
      and signed from it. A mismatch fails ingestion, which surfaces late.
- [ ] **Do not create a subscription add-on.** The app is listed free and the
      subscription is bought on the website — see the third-party commerce
      decision above. Tick the third-party-purchase declaration instead.
- [ ] **Put a `trial`-plan override code in the submission notes.** A reviewer
      installing a free app that asks for a licence key sees a product that
      does nothing, which is a rejection.
- [ ] Upload the MSIX and the six screenshots, and paste the listing copy
- [ ] **WACK: needs an elevated shell.** `appcert.exe` is installed at
      `C:\Program Files (x86)\Windows Kits\10\App Certification Kit\`.

**Signing is NOT a submission blocker.** Partner Center accepts an unsigned
`.msix` and re-signs it on publish. A self-signed certificate is only needed to
*sideload* the package for local testing, and for that there is a simpler route
that skips MSIX, certificates and elevation entirely — see below.


---

## Trying it on your own machine before it is public

**The quickest route needs no package, no certificate and no elevation:** run
the onedir build directly.

```
C:\Users\SpencerFields\dawnlist\dist\Dawnlist\Dawnlist.exe
```

That directory *is* what goes inside the MSIX — same binary, same store
variant, same 50 catalogues — so it exercises exactly the code that will be
submitted. Copy the whole `dist\Dawnlist` folder to the laptop and run the exe
from inside it; it is a onedir build, so the folder must travel intact.

Because it carries the store flag, entitlement is granted by possession and it
will not ask for a licence key. That is correct for the Store build and correct
for your own testing.

`Dawnlist.exe --doctor` prints the build variant, the catalogue count and every
path it uses. Run it first on the laptop: it is the fastest way to confirm the
copy arrived whole.

**Sideloading the MSIX instead** takes a self-signed certificate whose subject
matches the manifest Publisher exactly
(`CN=A7D4B6C0-27D4-4F66-82EB-82F5DD466788`), that certificate trusted on the
target machine, and an elevated shell. It tests the packaging rather than the
app, and the Store re-signs on publish anyway — so it is worth doing only when
you specifically want to prove the MSIX installs.

**The real closed beta is a Partner Center package flight or a private
audience**, and both require the app to be submitted and through certification
first. Neither is available until the identity above is confirmed.
