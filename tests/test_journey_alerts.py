"""The 2.0 journey, through the app's own door: an alert email lands in the
chosen folder, the daily run reads it, the shortlist becomes a decision, the
decision opens a board entry, and a draft is written.

`test_smoke_end_to_end` walks the same chain with a stubbed provider, so it
cannot see the seams 2.0 added: the folder setting and the account the
provider is built from, the one-read-per-run query, the mark that moves only
after a stored run, and a second run that must read nothing twice. Only two
boundaries are faked here, both network: the IMAP server and the model.
"""
import re
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path

import pytest

from app.core import db
from app.core.board_repo import add_task, load_board, set_stage
from app.core.tracker import Stage
from app.core.email_accounts import EmailAccount, Provider, save_email_account
from app.feed import mailbox
from app.main import NotConfigured, run_daily_search
from app.outreach.run import due_today, prepare_drafts
from app.outreach.voice import build_profile
from app.ui.adapter import record_decision, rows_from_outcome
from tests.test_mailbox import FakeIMAP
from tests.test_main import seed

TODAY = date.today()
#: Drafting never lands on a Monday or a Friday, so it is walked on a Tuesday.
TUE = date(2026, 12, 8)

DIGEST = """\
<html><body>
<p>Your job alert for hospitality strategy</p>
<a href="https://www.example-board.com/jobs/view/3921884471/?refId=AAA111">
  Director of Asset Strategy
</a>
<div>Round Hill Capital &middot; London, United Kingdom</div>
<a href="https://www.example-board.com/jobs/view/3921884999/?refId=BBB222">
  Night Auditor
</a>
<div>Rocco Forte Hotels &middot; London</div>
</body></html>
"""


def alert(subject="Your job alert") -> bytes:
    sent = format_datetime(datetime.now(timezone.utc))
    return (f"From: alerts@example-board.com\r\nTo: me@example.com\r\n"
            f"Date: {sent}\r\nSubject: {subject}\r\nMIME-Version: 1.0\r\n"
            f"Content-Type: text/html; charset=utf-8\r\n\r\n{DIGEST}"
            ).encode("utf-8")


def model(request):
    """Stands in for the model: the strategy role fits, nothing else does."""
    text = request["messages"][0]["content"]
    refs = re.findall(r'ref="([^"]+)"', text)
    return {"verdicts": [
        {"job_ref": r, "bucket": "strong" if r.endswith("3921884471") else
         "rejected", "reason": "matches the brief",
         "disqualifying_quote": None, "requirement_checked": True}
        for r in refs]}


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "journey.sqlite3")
    db.migrate(c)
    yield c
    c.close()


@pytest.fixture()
def server(monkeypatch):
    fake = FakeIMAP({101: alert()}, folders=[
        b'(\\HasNoChildren) "/" "INBOX"',
        b'(\\HasNoChildren) "/" "Job alerts"'])
    monkeypatch.setattr(mailbox, "_connect", lambda *a, **k: fake)
    monkeypatch.setattr("app.core.email_accounts.read_email_password",
                        lambda email: "app-specific")
    return fake


def test_an_alert_email_becomes_a_draft(conn, server, tmp_path):
    seed(conn, brief="Hospitality strategy roles in London.")
    save_email_account(conn, EmailAccount(Provider.ICLOUD, "me@example.com",
                                          "imap.mail.me.com"))

    # -- 1. no folder chosen: the run refuses and names it -----------------
    with pytest.raises(NotConfigured, match="folder"):
        run_daily_search(conn, send=model)
    assert not server.commands, "nothing may be read before a folder is chosen"

    # -- 2. the user picks the folder the Settings panel listed ------------
    names = mailbox.list_folders("imap.mail.me.com", 993, "me@example.com",
                                 "app-specific")
    assert "Job alerts" in names
    mailbox.save_folder(conn, "Job alerts")

    # -- 3. the first run reads the folder once, read-only -----------------
    outcome, report = run_daily_search(conn, send=model)
    assert outcome.complete, outcome.fetch_errors
    selects = [c for c in server.commands if c[0] == "SELECT"]
    assert selects == [("SELECT", '"Job alerts"', True)], selects
    assert not any(c[0] in ("STORE", "COPY", "MOVE", "EXPUNGE")
                   for c in server.commands), "the folder is read, never changed"
    fetches = [c for c in server.commands if c[0] == "FETCH"]
    assert all("PEEK" in str(c) for c in fetches), "fetching must not mark read"

    rows = rows_from_outcome(outcome)
    shortlisted = [r for r in rows if r.bucket == "strong"]
    assert [r.title for r in shortlisted] == ["Director of Asset Strategy"], (
        [(r.title, r.bucket) for r in rows])
    assert report.swept >= 2

    # -- 4. the mark moved: a second run reads nothing twice ---------------
    assert mailbox.load_mark(conn), "a completed run must commit the mark"
    server.commands.clear()
    again, _ = run_daily_search(conn, send=model)
    assert not [r for r in rows_from_outcome(again)
                if r.title == "Director of Asset Strategy"], (
        "the same alert was read again on the next run")

    # -- 5. Pursue opens the board, and drafting has what it needs ---------
    record_decision(conn, shortlisted[0].job_id, "pursue")
    board = load_board(conn)
    assert [b.company for b in board] == ["Round Hill Capital"]
    oid = board[0].id
    conn.execute("INSERT INTO contacts(opportunity_id, name, email, created_at)"
                 " VALUES(?,?,?,?)", (oid, "Jo Bennett",
                                      "jo@roundhill.example", "x"))
    add_task(conn, str(oid), "Write to Jo Bennett", due_on=TUE)
    set_stage(conn, str(oid), Stage.CONTACTED)

    due = due_today(conn, today=TUE)
    assert len(due) == 1 and due[0].actionable, [d.blocked for d in due]
    drafts = prepare_drafts(
        conn, due, folder=tmp_path / "drafts", factsheet="Spencer Fields.",
        voice=build_profile([]), today=TUE,
        send=lambda _r: ("I am exploring strategy roles and am not selling "
                         "anything. Could we speak briefly?"))
    assert drafts.counts["drafted"] == 1, drafts.blocked
    assert Path(drafts.drafts.drafts[0].path).exists()
