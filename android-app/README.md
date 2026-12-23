# Dawnlist for Android tablets

Flutter 2.0 tablet app. Package `com.spencerfields.dawnlist`.

It reads one IMAP folder of job-alert emails (read-only), judges them against
your brief, and shows a shortlist and a board. Play Billing subscription
`dawnlist_monthly` at £9.99. Anthropic API key is the user's.

Phones are gated in the manifest (`requiresSmallestWidthDp=600`) and in the UI.

## Build a Play bundle

```
flutter build appbundle --release
```

Signing: `android/key.properties` (git-ignored) points at
`C:\Users\SpencerFields\signing\Dawnlist-Android-upload-keystore.jks`.
Password is in Credential Manager, service `dawnlist-android-upload-keystore`.

## Play

App exists on the **SFields** organisation account (`Apps@spencerfields.com`).

| | |
|---|---|
| Package | `com.spencerfields.dawnlist` |
| Play app id | `4972930072982409648` |
| Developer id | `5851342681408037291` |
| Upload keystore | `C:\Users\SpencerFields\signing\Dawnlist-Android-upload-keystore.jks` |
| Subscription product | `dawnlist_monthly` (Active, UK GBP 9.99 inclusive) |
| Internal testers | https://play.google.com/apps/internaltest/4701259782478735778 |

```
python tools/play_listing.py
python tools/play_listing.py --apply
python tools/play_upload.py --aab android-app/build/app/outputs/bundle/release/app-release.aab
```

21 Dec 2026: production submission **1** is In review (sent 19:31). AAB 1 (2.0.0)
on production, 178 countries, 32 store-listing locales (en-GB default plus
`store/play/listings/*.json`), tablet screenshots on each. Advertising ID = No.
Copy: `store/play/LISTING.md`. Data safety: `store/play/DATA-SAFETY.md`.
