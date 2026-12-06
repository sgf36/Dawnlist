"""The daily source of postings: the user's own job-alert folder.

    provider = mailbox_provider(conn)        # None when nothing is set up
    result   = provider.search(query)        # every new alert, parsed
    provider.commit(conn)                    # only once the run has stored them

WHY THIS IS THE SOURCE
----------------------
Dawnlist does not buy postings. Every job board the user already relies on
will email them a digest of new roles for the searches they save there, and
those digests are the postings that matter to that person, from the boards
they chose. The user files them into one folder of their own mailbox — a
rule in their mail program does it — and each morning Dawnlist reads what
arrived since the last run.

It uses the IMAP account the user already gave Dawnlist for placing drafts.
No second credential, no new kind of access.

WHAT IT WILL NOT DO
-------------------
  * It never changes the mailbox. The folder is opened read-only (EXAMINE)
    and bodies are fetched with BODY.PEEK, so a digest Dawnlist has read is
    still unread in the user's own mail program.
  * It reads ONE folder, the one the user chose by name. Never the inbox by
    default: an inbox holds everything else in somebody's life, and the
    parser has no business seeing it.
  * It sends nothing anywhere. The parsed postings go into the local database
    exactly as a dragged `.eml` file does — the same parser, the same ids — so
    a digest that was both dragged in and filed is one posting, not two.

THE MARK MOVES ONLY AFTER THE RUN HAS STORED WHAT IT READ
---------------------------------------------------------
The highest UID read is held on the provider and written by `commit()`, which
the run calls after the postings are persisted. A run that fails half way
therefore reads the same messages again next time instead of skipping them.
A mark is only trusted while the folder's UIDVALIDITY is unchanged: a server
that renumbers the folder would otherwise make the mark point at nothing, and
every new message would look old.
"""
from __future__ import annotations

import base64
import imaplib
import json
import re
import ssl
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable

from app.feed.alert_email import PROVIDER as ALERT_PROVIDER
from app.feed.alert_email import parse_bytes
from app.feed.base import FeedProvider, FetchResult, SearchQuery

#: The folder the user chose. Absent means "not set up", never "the inbox".
FOLDER_SETTING = "alerts_folder"

#: `{"folder", "uidvalidity", "last_uid"}` — how far the folder has been read.
MARK_SETTING = "alerts_mark"

#: How far back the first read of a folder goes. Older digests describe roles
#: that are mostly filled, and the posted-within gate would drop them anyway.
FIRST_READ_DAYS = 14

#: Messages read in one run. A folder that suddenly holds thousands (a rule
#: pointed at the wrong sender) must not turn one morning into an hour of
#: assessment on the user's own key. The oldest unread are read first and the
#: rest wait for the next run, which is reported rather than hidden.
MAX_MESSAGES_PER_RUN = 150

NAME = "mailbox"


@dataclass(frozen=True)
class MailboxConfig:
    host: str
    port: int
    email: str
    password: str
    folder: str


class MailboxError(RuntimeError):
    """The folder could not be read. Never folded into 'no new postings'."""


def _setting(conn, key: str) -> str | None:
    row = conn.execute("SELECT value FROM settings WHERE key=?",
                       (key,)).fetchone()
    return row[0] if row else None


def _put(conn, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO settings(key, value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
    conn.commit()


def load_folder(conn) -> str:
    return (_setting(conn, FOLDER_SETTING) or "").strip()


def save_folder(conn, folder: str) -> None:
    """Choose the folder. Choosing a different one starts its reading afresh."""
    folder = (folder or "").strip()
    if folder != load_folder(conn):
        conn.execute("DELETE FROM settings WHERE key=?", (MARK_SETTING,))
    if folder:
        _put(conn, FOLDER_SETTING, folder)
    else:
        conn.execute("DELETE FROM settings WHERE key=?", (FOLDER_SETTING,))
        conn.commit()


def load_mark(conn) -> dict:
    raw = _setting(conn, MARK_SETTING)
    if not raw:
        return {}
    try:
        mark = json.loads(raw)
    except ValueError:
        return {}
    return mark if isinstance(mark, dict) else {}


def load_config(conn) -> MailboxConfig | None:
    """Everything needed to read the folder, or None if any part is missing."""
    folder = load_folder(conn)
    if not folder:
        return None
    from app.core.email_accounts import load_email_account, read_email_password

    account = load_email_account(conn)
    if account is None:
        return None
    try:
        password = read_email_password(account.email)
    except Exception:  # noqa: BLE001 - an unreadable keyring is "not set up"
        password = None
    if not password:
        return None
    return MailboxConfig(account.imap_host, account.imap_port, account.email,
                         password, folder)


# ---------------------------------------------------------------------------
# Folder names. IMAP sends them in "modified UTF-7" (RFC 3501 5.1.3), so a
# folder called "Offres d'emploi" or "求人" arrives as `&AMk-...`. The raw name
# is what SELECT needs; the decoded one is what a person recognises.
# ---------------------------------------------------------------------------

_LIST_LINE = re.compile(r'^\((?P<flags>[^)]*)\)\s+(?:"[^"]*"|NIL)\s+(?P<name>.+)$')


def decode_folder_name(raw: str) -> str:
    def _one(match: re.Match) -> str:
        chunk = match.group(1)
        if chunk == "":
            return "&"
        data = chunk.replace(",", "/")
        data += "=" * (-len(data) % 4)
        try:
            return base64.b64decode(data).decode("utf-16-be")
        except (ValueError, UnicodeDecodeError):
            return match.group(0)
    return re.sub(r"&([^-]*)-", _one, raw)


def parse_list_response(lines) -> list[str]:
    """Selectable folder names, raw, from an IMAP LIST response."""
    names: list[str] = []
    for line in lines or []:
        if isinstance(line, tuple):
            # A literal: (b'(\\HasNoChildren) "/" {8}', b'Job alerts')
            head, literal = line[0], line[1]
            flags = head.decode("utf-8", "replace")
            if "\\Noselect" in flags or "\\NonExistent" in flags:
                continue
            names.append(literal.decode("utf-8", "replace"))
            continue
        if not isinstance(line, bytes):
            continue
        match = _LIST_LINE.match(line.decode("utf-8", "replace"))
        if not match:
            continue
        if "\\Noselect" in match["flags"] or "\\NonExistent" in match["flags"]:
            continue
        name = match["name"].strip()
        if name.startswith('"') and name.endswith('"'):
            name = name[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        names.append(name)
    return names


def _quote(folder: str) -> str:
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _connect(host: str, port: int, email: str, password: str):
    conn = imaplib.IMAP4_SSL(host, port,
                             ssl_context=ssl.create_default_context())
    conn.login(email, password)
    return conn


def list_folders(host: str, port: int, email: str, password: str, *,
                 connect: Callable | None = None) -> list[str]:
    """Every folder the account can open, raw names, in the server's order."""
    conn = (connect or _connect)(host, port, email, password)
    try:
        status, data = conn.list()
        if status != "OK":
            raise MailboxError(f"the server would not list folders ({status})")
        return parse_list_response(data)
    finally:
        try:
            conn.logout()
        except Exception:  # noqa: BLE001
            pass


def _imap_date(day: date) -> str:
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    return f"{day.day:02d}-{months[day.month - 1]}-{day.year}"


def _uidvalidity(conn) -> str:
    try:
        typ, data = conn.response("UIDVALIDITY")
        if data and data[0]:
            value = data[0]
            return value.decode() if isinstance(value, bytes) else str(value)
    except Exception:  # noqa: BLE001
        pass
    return ""


class MailboxAlertsProvider(FeedProvider):
    """Reads the new job-alert emails in one folder, once per run."""

    name = NAME

    def __init__(self, config: MailboxConfig, *, mark: dict | None = None,
                 connect: Callable | None = None,
                 today: date | None = None):
        self._config = config
        self._mark = dict(mark or {})
        self._connect = connect or _connect
        self._today = today
        self._result: FetchResult | None = None
        self._next_mark: dict | None = None
        self.messages_read = 0

    # A run may ask once per saved label; the folder is read once regardless.
    def search(self, query: SearchQuery) -> FetchResult:
        if self._result is None:
            self._result = self._read()
        return self._result

    def credits_used(self) -> int:
        return 0                    # nobody is billed for the user's own mail

    def _read(self) -> FetchResult:
        cfg = self._config
        try:
            conn = self._connect(cfg.host, cfg.port, cfg.email, cfg.password)
        except (imaplib.IMAP4.error, OSError) as exc:
            return FetchResult(jobs=[], error=f"could not sign in to "
                                              f"{cfg.host}: {exc}")
        try:
            status, _ = conn.select(_quote(cfg.folder), readonly=True)
            if status != "OK":
                return FetchResult(
                    jobs=[], error=f"the folder “{decode_folder_name(cfg.folder)}” "
                                   f"could not be opened — has it been renamed?")
            validity = _uidvalidity(conn)
            same_folder = (self._mark.get("folder") == cfg.folder
                           and str(self._mark.get("uidvalidity", "")) == validity)
            last_uid = int(self._mark.get("last_uid", 0)) if same_folder else 0

            if last_uid:
                status, data = conn.uid("SEARCH", None, f"UID {last_uid + 1}:*")
            else:
                since = (self._today or date.today()) - timedelta(
                    days=FIRST_READ_DAYS)
                status, data = conn.uid("SEARCH", None, "SINCE",
                                        _imap_date(since))
            if status != "OK":
                return FetchResult(jobs=[], error="the folder could not be "
                                                  "searched")
            uids = sorted({int(u) for u in (data[0] or b"").split()
                           if u.isdigit() and int(u) > last_uid})
            # More than one run's worth: read the OLDEST run's worth, so
            # nothing is passed over for ever. The mark advances to the end of
            # what was read and the next run carries on from there.
            skipped = max(0, len(uids) - MAX_MESSAGES_PER_RUN)
            batch = uids[:MAX_MESSAGES_PER_RUN]

            jobs, keys = [], set()
            for uid in batch:
                status, parts = conn.uid("FETCH", str(uid), "(BODY.PEEK[])")
                if status != "OK" or not parts:
                    continue
                for part in parts:
                    if isinstance(part, tuple) and len(part) > 1:
                        for job in parse_bytes(part[1],
                                               source=cfg.folder):
                            if job.dedup_key not in keys:
                                keys.add(job.dedup_key)
                                jobs.append(job)
                        break
                self.messages_read += 1

            top = max(batch) if batch else last_uid
            self._next_mark = {"folder": cfg.folder, "uidvalidity": validity,
                               "last_uid": top}
            return FetchResult(jobs=jobs, pages_fetched=1,
                               exhausted=not skipped, credits_estimate=0,
                               matched=None, not_fetched=0)
        except (imaplib.IMAP4.error, OSError) as exc:
            return FetchResult(jobs=[], error=f"reading the folder failed: {exc}")
        finally:
            try:
                conn.logout()
            except Exception:  # noqa: BLE001
                pass

    def commit(self, conn) -> None:
        """Record how far the folder has been read. Call after persisting."""
        if self._next_mark is not None:
            _put(conn, MARK_SETTING, json.dumps(self._next_mark))


def mailbox_provider(conn, *, connect: Callable | None = None,
                     today: date | None = None) -> MailboxAlertsProvider | None:
    config = load_config(conn)
    if config is None:
        return None
    return MailboxAlertsProvider(config, mark=load_mark(conn),
                                 connect=connect, today=today)


__all__ = ["ALERT_PROVIDER", "FOLDER_SETTING", "MARK_SETTING",
           "MailboxAlertsProvider", "MailboxConfig", "MailboxError",
           "decode_folder_name", "list_folders", "load_config", "load_folder",
           "mailbox_provider", "parse_list_response", "save_folder"]
