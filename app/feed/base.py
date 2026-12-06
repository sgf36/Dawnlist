"""The source contract: where a run's postings come from.

Every source — the user's job-alert folder, dragged alert emails, a pasted
posting — hands the run the same normalised `Job` through this one shape, so
dedup, screening, assessment and the board never know which it was.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime

from app.feed.models import Job


class FeedError(RuntimeError):
    """A fetch that failed. NEVER swallowed into 'no new jobs' (spec 6.2)."""


@dataclass
class SearchQuery:
    """One search the user is looking for, and where.

    A source that searches by itself would use every field. The job-alert
    folder does not — the job boards applied the search before emailing it —
    so for a daily run these fields describe the alert the user set up, and
    `location`, `employment` and the exclusions are applied by the run's
    gates after reading.
    """
    label: str
    titles: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    companies: list[str] = field(default_factory=list)
    posted_within_days: int | None = None
    #: The last time this search was read, for a source that can read only
    #: what is newer.
    discovered_since: datetime | None = None
    #: Ids already held, for a source that can leave them out.
    exclude_job_ids: tuple[str, ...] = ()
    max_results: int = 100
    #: Place names, as the user typed them.
    cities: list[str] = field(default_factory=list)
    #: Only what the user explicitly ruled out: an exclusion hides a posting
    #: before anything has read it, so a doubtful one costs a real role.
    exclude_title_terms: list[str] = field(default_factory=list)
    exclude_companies: list[str] = field(default_factory=list)
    #: Words to look for in the job DESCRIPTION, not the title. Covers roles
    #: whose function is named in the text but not in the title — "Hotel
    #: Asset Manager" appearing in a description headed "Vice President,
    #: Investments".
    description_keywords: list[str] = field(default_factory=list)
    #: Where `titles` is meant to match: "title", "description" or "both".
    #: Carried into the text Settings offers for pasting into a job board.
    search_type: str = "title"


@dataclass
class FetchResult:
    """Always carries the funnel numbers with the rows (spec 6.3)."""
    jobs: list[Job]
    pages_fetched: int = 0
    exhausted: bool = False          # spec 10.1: paginated to exhaustion?
    credits_estimate: int = 0
    error: str | None = None
    #: How many postings the query actually MATCHED upstream, when the provider
    #: reports it. `None` means unsized, which is not the same as zero.
    matched: int | None = None
    #: Matched but deliberately not fetched. Non-zero means the user is being
    #: shown less than exists, and something has to say so.
    not_fetched: int = 0
    #: Rows read BEFORE this app's own filters, when the source cannot filter
    #: for us, so a small `jobs` next to a large `scanned` reads as "the
    #: filters were strict", not "the search found little".
    scanned: int = 0
    #: Sources that could NOT be read this time although others answered,
    #: as ``{"provider", "code", "error"}``: a partial result, which must be
    #: said rather than folded into "nothing new".
    degraded: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def shortfall(self) -> str | None:
        """The sentence the user is owed when the run saw less than existed.

        spec 6.2: a truncated read is NEVER presented as "no new jobs".
        """
        if self.not_fetched:
            return (f"{self.not_fetched} of {self.matched} matching jobs "
                    f"could not be read this run")
        if not self.exhausted:
            return "not all matching jobs could be read this run"
        return None

    def raise_if_failed(self) -> "FetchResult":
        if self.error:
            raise FeedError(self.error)
        return self


class FeedProvider(ABC):
    name: str

    @abstractmethod
    def search(self, query: SearchQuery) -> FetchResult: ...

    @abstractmethod
    def credits_used(self) -> int | None: ...


class RateLimiter:
    """For a source with rate limits. spec 10.1: a rate-limit error and a gateway timeout need OPPOSITE
    remedies. Retry a 504 immediately; for a 429 an instant retry just re-hits
    the limit, so read retryAfter, sleep it out, then retry once.

    **The binding cap is often the HOURLY one, not the per-minute headline.**
    With a service allowing 4/second, 10/minute, 50/hour and 400/day, a limiter that only enforces 6-second spacing satisfies 10/minute while
    sailing past 50/hour after eight minutes of steady work. Every window is
    enforced here, and `wait()` sleeps for whichever binds.
    """

    def __init__(self, per_second: int = 4, per_minute: int = 10,
                 per_hour: int = 50, per_day: int = 400):
        # (window seconds, max calls, timestamps)
        self._windows: list[tuple[float, int, list[float]]] = [
            (1.0, per_second, []),
            (60.0, per_minute, []),
            (3600.0, per_hour, []),
            (86400.0, per_day, []),
        ]

    def _sleep_needed(self, now: float) -> float:
        wait = 0.0
        for span, cap, hits in self._windows:
            if cap <= 0:
                continue
            hits[:] = [t for t in hits if now - t < span]
            if len(hits) >= cap:
                # The oldest call in this window has to age out first.
                wait = max(wait, span - (now - hits[0]))
        return wait

    def wait(self) -> None:
        while True:
            now = time.monotonic()
            needed = self._sleep_needed(now)
            if needed <= 0:
                break
            time.sleep(needed)
        now = time.monotonic()
        for _span, _cap, hits in self._windows:
            hits.append(now)

    def would_wait(self) -> float:
        """Seconds the next call would block for. Never sleeps — for planning
        a run and for telling the user why a sweep is slow."""
        return self._sleep_needed(time.monotonic())


def parse_date(value) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip().replace("Z", "+00:00")
    for parse in (datetime.fromisoformat,):
        try:
            return parse(text).date()
        except ValueError:
            pass
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
