-- Migration 015 — drop the provider table and the usage counts, unused since 2.0.
--
--   npx wrangler d1 execute dawnlist --remote --file <full path to this file>
--
-- Apply ONCE, AFTER deploying the 2.0 Worker. Safe to re-run: IF EXISTS.
--
-- WHY. `providers` was the kill switch and failover order for the job search
-- behind /v1/search. 2.0 removed that route and every line of code that read
-- the table, and nothing else in the repository reads or writes it. Dropping
-- it also removes the only rows that could suggest a search still runs.
--
-- WHAT IS DELIBERATELY KEPT, AND WHY:
--   licences.max_postings_per_day, max_refreshes_per_day, max_saved_queries
--                      no longer written or read by this Worker, and the 1.x
--                      Worker still writes them until 2.0 is deployed.
--                      Dropping a column is irreversible; leaving a nullable
--                      one costs nothing.
--
-- usage_daily GOES. Nothing has written it since 2.0, and the 2.0 privacy
-- policy (4 December 2026) says Dawnlist's servers hold the licence record and
-- nothing else. The old policy's twelve months was a MAXIMUM, so deleting the
-- counts sooner keeps that promise; keeping them would break the new one.

DROP TABLE IF EXISTS providers;
DROP TABLE IF EXISTS usage_daily;
