"""The job-alert folder: the daily source of postings since 2.0.

Nothing here touches a real mailbox. `FakeIMAP` answers the handful of
commands the provider sends, and records them, so the tests can say what was
NOT sent as well as what was: no STORE, no non-PEEK fetch, no SELECT of a
folder the user did not choose.
"""
from __future__ import annotations

import json
from datetime import date

import pytest

from app.core import db
from app.core.email_accounts import EmailAccount, Provider, save_email_account
from app.feed import mailbox
from app.feed.base import SearchQuery
from tests.test_alert_email import DIGEST

Q = SearchQuery(label="job alerts")


def eml(html: str = DIGEST) -> bytes:
    return ("From: alerts@example-board.com\r\nTo: me@example.com\r\n"
            "Subject: Your job alert\r\nMIME-Version: 1.0\r\n"
            "Content-Type: text/html; charset=utf-8\r\n\r\n" + html).encode()


class FakeIMAP:
    def __init__(self, messages: dict[int, bytes], *, validity="7",
                 folders=None, select_ok=True):
        self.messages = messages
        self.validity = validity
        self.folders = folders or []
        self.select_ok = select_ok
        self.commands: list = []
        self.logged_out = False

    # what the provider calls
    def select(self, name, readonly=False):
        self.commands.append(("SELECT", name, readonly))
        return ("OK" if self.select_ok else "NO"), [b"1"]

    def response(self, code):
        return code, [self.validity.encode()]

    def uid(self, command, *args):
        self.commands.append((command,) + args)
        if command == "SEARCH":
            if args[1].startswith("UID "):
                low = int(args[1][4:].split(":")[0])
                hits = [u for u in self.messages if u >= low]
                # Like a real server: "N:*" always matches the highest UID,
                # even when it is below N.
                if not hits and self.messages:
                    hits = [max(self.messages)]
            else:
                hits = list(self.messages)
            return "OK", [" ".join(map(str, sorted(hits))).encode()]
        if command == "FETCH":
            uid = int(args[0])
            return "OK", [(f"{uid} (UID {uid} BODY[] {{n}}".encode(),
                           self.messages[uid]), b")"]
        raise AssertionError(f"unexpected command {command}")

    def list(self):
        return "OK", self.folders

    def logout(self):
        self.logged_out = True


def config(folder="Job alerts"):
    return mailbox.MailboxConfig("imap.example.com", 993, "me@example.com",
                                 "pw", folder)


def provider(fake, *, mark=None, folder="Job alerts"):
    return mailbox.MailboxAlertsProvider(
        config(folder), mark=mark, connect=lambda *a: fake,
        today=date(2026, 12, 4))


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "t.sqlite3")
    db.migrate(c)
    yield c
    c.close()


# -- reading -----------------------------------------------------------------

def test_new_alerts_are_parsed_into_postings():
    fake = FakeIMAP({1: eml()})
    result = provider(fake).search(Q)
    assert result.ok and result.exhausted
    assert {j.title for j in result.jobs} >= {"Director of Asset Management",
                                              "Cluster Revenue Manager"}
    assert all(j.provider == mailbox.ALERT_PROVIDER for j in result.jobs)


def test_the_mailbox_is_never_changed():
    """Read-only SELECT (EXAMINE) and BODY.PEEK: a digest Dawnlist has read is
    still unread in the user's own mail program."""
    fake = FakeIMAP({1: eml(), 2: eml()})
    provider(fake).search(Q)
    select = [c for c in fake.commands if c[0] == "SELECT"]
    assert select == [("SELECT", '"Job alerts"', True)]
    fetches = [c for c in fake.commands if c[0] == "FETCH"]
    assert fetches and all(c[2] == "(BODY.PEEK[])" for c in fetches)
    assert not [c for c in fake.commands if c[0] in ("STORE", "COPY", "MOVE",
                                                     "EXPUNGE")]
    assert fake.logged_out


def test_the_folder_is_read_once_however_many_labels_ask():
    fake = FakeIMAP({1: eml()})
    p = provider(fake)
    first = p.search(Q)
    second = p.search(SearchQuery(label="another"))
    assert first is second
    assert len([c for c in fake.commands if c[0] == "SELECT"]) == 1


def test_the_same_posting_in_two_digests_is_one_posting():
    fake = FakeIMAP({1: eml(), 2: eml()})
    result = provider(fake).search(Q)
    keys = [j.dedup_key for j in result.jobs]
    assert len(keys) == len(set(keys)) == 3


def test_the_first_read_goes_back_a_fortnight_not_for_ever():
    fake = FakeIMAP({1: eml()})
    provider(fake).search(Q)
    search = [c for c in fake.commands if c[0] == "SEARCH"][0]
    assert search[2:] == ("SINCE", "20-Nov-2026")


def test_a_later_read_starts_after_the_mark():
    fake = FakeIMAP({5: eml(), 6: eml()})
    mark = {"folder": "Job alerts", "uidvalidity": "7", "last_uid": 5}
    p = provider(fake, mark=mark)
    result = p.search(Q)
    search = [c for c in fake.commands if c[0] == "SEARCH"][0]
    assert search[2] == "UID 6:*"
    assert [c[1] for c in fake.commands if c[0] == "FETCH"] == ["6"]
    assert result.jobs


def test_nothing_new_is_an_empty_clean_read_not_the_last_message_again():
    """`UID N:*` matches the highest UID even when it is below N. Reading it
    again every morning would re-offer the same digest for ever."""
    fake = FakeIMAP({5: eml()})
    mark = {"folder": "Job alerts", "uidvalidity": "7", "last_uid": 5}
    result = provider(fake, mark=mark).search(Q)
    assert result.ok and result.jobs == []
    assert not [c for c in fake.commands if c[0] == "FETCH"]


def test_a_renumbered_folder_is_read_afresh():
    """A mark from before the server renumbered the folder points at nothing;
    trusting it would make every new message look old."""
    fake = FakeIMAP({1: eml()}, validity="8")
    mark = {"folder": "Job alerts", "uidvalidity": "7", "last_uid": 900}
    result = provider(fake, mark=mark).search(Q)
    assert result.jobs
    assert [c for c in fake.commands if c[0] == "SEARCH"][0][2] == "SINCE"


def test_a_flood_is_read_oldest_first_and_reported_as_partial():
    many = {u: eml() for u in range(1, mailbox.MAX_MESSAGES_PER_RUN + 11)}
    fake = FakeIMAP(many)
    p = provider(fake)
    result = p.search(Q)
    fetched = [int(c[1]) for c in fake.commands if c[0] == "FETCH"]
    assert fetched == list(range(1, mailbox.MAX_MESSAGES_PER_RUN + 1))
    assert not result.exhausted and result.shortfall
    assert p._next_mark["last_uid"] == mailbox.MAX_MESSAGES_PER_RUN


def test_a_missing_folder_is_an_error_not_an_empty_morning():
    result = provider(FakeIMAP({}, select_ok=False)).search(Q)
    assert not result.ok and "renamed" in result.error


def test_a_failed_sign_in_is_an_error_not_an_empty_morning():
    def refuse(*a):
        raise OSError("connection refused")
    p = mailbox.MailboxAlertsProvider(config(), connect=refuse)
    result = p.search(Q)
    assert not result.ok and "imap.example.com" in result.error


def test_nobody_is_billed_for_the_users_own_mail():
    assert provider(FakeIMAP({})).credits_used() == 0


# -- the mark ------------------------------------------------------------------

def test_the_mark_is_written_only_by_commit(conn):
    p = provider(FakeIMAP({3: eml()}))
    p.search(Q)
    assert mailbox.load_mark(conn) == {}, "reading alone must not move it"
    p.commit(conn)
    assert mailbox.load_mark(conn) == {"folder": "Job alerts",
                                       "uidvalidity": "7", "last_uid": 3}


def test_choosing_another_folder_forgets_the_old_mark(conn):
    mailbox.save_folder(conn, "Job alerts")
    conn.execute("INSERT INTO settings(key, value) VALUES(?,?)",
                 (mailbox.MARK_SETTING, json.dumps({"last_uid": 9})))
    conn.commit()
    mailbox.save_folder(conn, "Job alerts")
    assert mailbox.load_mark(conn), "the same folder keeps its place"
    mailbox.save_folder(conn, "Alerts/Boards")
    assert mailbox.load_mark(conn) == {}
    assert mailbox.load_folder(conn) == "Alerts/Boards"


# -- set-up ----------------------------------------------------------------------

def test_no_folder_means_no_provider_never_the_inbox(conn, monkeypatch):
    save_email_account(conn, EmailAccount(Provider.ICLOUD, "me@example.com",
                                          "imap.mail.me.com"))
    monkeypatch.setattr("app.core.email_accounts.read_email_password",
                        lambda email: "pw")
    assert mailbox.mailbox_provider(conn) is None
    mailbox.save_folder(conn, "Job alerts")
    p = mailbox.mailbox_provider(conn, connect=lambda *a: FakeIMAP({}))
    assert p is not None and p._config.folder == "Job alerts"


def test_no_password_means_not_set_up(conn, monkeypatch):
    save_email_account(conn, EmailAccount(Provider.ICLOUD, "me@example.com",
                                          "imap.mail.me.com"))
    mailbox.save_folder(conn, "Job alerts")
    monkeypatch.setattr("app.core.email_accounts.read_email_password",
                        lambda email: None)
    assert mailbox.mailbox_provider(conn) is None


def test_build_provider_names_the_missing_folder(conn):
    from app.main import NotConfigured, build_provider
    with pytest.raises(NotConfigured, match="folder"):
        build_provider(conn)


# -- folder names ------------------------------------------------------------------

def test_modified_utf7_names_are_shown_as_people_write_them():
    assert mailbox.decode_folder_name("Offres d&IBk-emploi") == "Offres d’emploi"
    assert mailbox.decode_folder_name("Jobs &- alerts") == "Jobs & alerts"
    assert mailbox.decode_folder_name("INBOX") == "INBOX"


def test_the_list_response_keeps_selectable_folders_only():
    lines = [b'(\\HasNoChildren) "/" "INBOX"',
             b'(\\Noselect \\HasChildren) "/" "[Gmail]"',
             b'(\\HasNoChildren) "/" "Job alerts"',
             (b'(\\HasNoChildren) "/" {7}', b'Boards!'),
             b'(\\HasNoChildren) "/" Plain']
    assert mailbox.parse_list_response(lines) == ["INBOX", "Job alerts",
                                                  "Boards!", "Plain"]


def test_list_folders_signs_out_afterwards():
    fake = FakeIMAP({}, folders=[b'(\\HasNoChildren) "/" "Job alerts"'])
    assert mailbox.list_folders("h", 993, "e", "p",
                                connect=lambda *a: fake) == ["Job alerts"]
    assert fake.logged_out


# -- the settings panel ----------------------------------------------------------

@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_the_panel_saves_the_raw_name_of_the_folder_picked(qapp, conn):
    from app.ui.email_settings import EmailPanel

    save_email_account(conn, EmailAccount(Provider.ICLOUD, "me@example.com",
                                          "imap.mail.me.com"))
    panel = EmailPanel(conn=conn, folder_lister=lambda *a: [])
    panel._folders_loaded(["INBOX", "Offres d&IBk-emploi"])
    assert panel.folder_combo.currentIndex() == -1, "never pre-select the inbox"
    panel.folder_combo.setCurrentIndex(1)
    assert panel.folder_combo.currentText() == "Offres d’emploi"
    panel.save_folder()
    assert mailbox.load_folder(conn) == "Offres d&IBk-emploi"
    panel.close()


def test_the_panel_says_an_account_comes_first(qapp, conn):
    from app.i18n import set_locale, tr
    from app.ui.email_settings import EmailPanel

    set_locale("en")
    panel = EmailPanel(conn=conn, folder_lister=lambda *a: [])
    assert panel.folder_state.text() == tr("alerts.needs_account")
    assert not panel.btn_folders.isEnabled()
    panel.close()


# -- dropped files -----------------------------------------------------------------

def test_dropped_alert_files_are_kept_and_nothing_else(tmp_path):
    from app.main import keep_alert_files

    src = tmp_path / "in"
    src.mkdir()
    (src / "a.eml").write_bytes(eml())
    (src / "b.EML").write_bytes(eml())
    (src / "cv.pdf").write_bytes(b"%PDF")
    dest = tmp_path / "alerts"
    (dest).mkdir()
    (dest / "a.eml").write_bytes(b"older")
    assert keep_alert_files([src / "a.eml", src / "b.EML", src / "cv.pdf"],
                            folder=dest) == 2
    assert (dest / "a.eml").read_bytes() == b"older", "never overwritten"
    assert sorted(p.name for p in dest.iterdir()) == ["a-1.eml", "a.eml", "b.EML"]
