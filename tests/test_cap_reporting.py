"""A run that read less than existed must SAY so, with the numbers.

spec 6.2 forbids presenting a truncated fetch as "no new jobs". "Results are
partial" invites the user to assume a bug; "89 of 90 could not be read this
run" is a fact they can act on.
"""
import pytest

from app.core import db
from app.core.pipeline import run_morning
from app.core.rules import RuleTable
from app.feed.base import FeedProvider, FetchResult, SearchQuery
from app.feed.models import Job


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "t.sqlite3")
    db.migrate(c)
    yield c
    c.close()


def job(jid):
    return Job(provider="jobboard", provider_job_id=jid,
               title="Head of Strategy", company="Acme",
               description_text="A strategy role.")


class StubProvider(FeedProvider):
    name = "jobboard"

    def __init__(self, result):
        self.result = result

    def search(self, query):
        return self.result

    def credits_used(self):
        return 0


RULES = RuleTable(strong_terms=["strategy"])
Q = SearchQuery(label="strategy", titles=["strategy"])


def _send(request):
    import re
    refs = re.findall(r'ref="([^"]+)"', request["messages"][0]["content"])
    return {"verdicts": [{"job_ref": r, "bucket": "strong", "reason": "fits",
                          "disqualifying_quote": None,
                          "requirement_checked": True} for r in refs]}


# --- the shortfall sentence -------------------------------------------------

def test_a_complete_fetch_has_no_shortfall():
    r = FetchResult(jobs=[job("a")], pages_fetched=1, exhausted=True)
    assert r.shortfall is None


def test_a_partial_read_states_its_numbers():
    r = FetchResult(jobs=[job("a")], pages_fetched=1, exhausted=False,
                    matched=90, not_fetched=89)
    s = r.shortfall
    assert "89" in s and "90" in s


def test_unpaginated_still_reports_even_when_unsized():
    r = FetchResult(jobs=[job("a")], pages_fetched=1, exhausted=False)
    assert r.shortfall == "not all matching jobs could be read this run"


# --- and it has to reach the run --------------------------------------------

def test_an_uncapped_complete_run_stays_clean(conn):
    provider = StubProvider(FetchResult(
        jobs=[job("a")], pages_fetched=1, exhausted=True, credits_estimate=1))

    out = run_morning(conn, provider, [Q], RULES, fit_brief="b", factsheet="f",
                      send=_send)

    assert out.fetch_errors == []
    assert out.complete
