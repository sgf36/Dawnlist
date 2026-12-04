"""Render the email account and job-alert folder panel for the Store set.

Since 2.0 this is where a user's postings come from, so it replaces the old
searches screenshot as `07-settings`. The real `SettingsWindow` is rendered
with the real `EmailPanel`, against a throwaway database holding a connected
account and a chosen folder: nothing here touches a mail server. The folder
list is handed to the panel exactly as a server's LIST answer would arrive,
raw names included, so the screenshot shows the decoded names a person sees.

    .venv/Scripts/python tools/render_alerts.py     # writes docs/settings-alerts.png
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from tools.fixture_i18n import t  # noqa: E402

STORE_SIZE = (1366, 768)

#: As a mail server lists them. The alert folder is the one a mail rule files
#: the boards' digests into; the others are what every account also has.
FIXTURE_FOLDERS = ["INBOX", "Archive", "Drafts", "Sent", "Job alerts",
                   "Receipts", "Travel"]
ALERT_FOLDER = "Job alerts"


def render_hidden(widget, size):
    widget.setAttribute(Qt.WA_DontShowOnScreen, True)
    widget.resize(*size)
    widget.show()
    return widget


def build_alerts(*, size=None):
    """The Settings window, scrolled to the email account and alert folder."""
    from app.core import db
    from app.core.email_accounts import (EmailAccount, Provider,
                                         save_email_account)
    from app.feed.mailbox import save_folder
    from app.ui.email_settings import EmailPanel
    from app.ui.settings import SettingsWindow

    # NEVER the real keyring. The Settings window shows the first and last
    # characters of a stored Anthropic key, and a first render of this screen
    # put the developer's own key fragment into a store screenshot.
    import keyring
    from keyring.backends.null import Keyring as NullKeyring
    keyring.set_keyring(NullKeyring())

    tmp = Path(tempfile.mkdtemp(prefix="dawnlist-render-"))
    conn = db.connect(tmp / "render.sqlite3")
    db.migrate(conn)
    save_email_account(conn, EmailAccount(Provider.ICLOUD,
                                          "you@example.com",
                                          "imap.mail.me.com"))
    folder = t(ALERT_FOLDER)
    save_folder(conn, folder)

    panel = EmailPanel(conn=conn, folder_lister=lambda *a: [])
    names = [folder if n == ALERT_FOLDER else n for n in FIXTURE_FOLDERS]
    panel._folders_loaded(names)
    panel._refresh_folder()

    win = SettingsWindow(variant="store_iap", email=panel)
    render_hidden(win, size or STORE_SIZE)
    for _ in range(12):
        QApplication.instance().processEvents()
    # The account and the folder together, from the panel's own heading: the
    # Anthropic key panel above it is not what this screenshot is about.
    top = panel.mapTo(win.scroll.widget(), panel.rect().topLeft()).y()
    win.scroll.verticalScrollBar().setValue(max(0, top - 16))
    for _ in range(4):
        QApplication.instance().processEvents()
    return win


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = build_alerts()
    out = Path(__file__).resolve().parents[1] / "docs" / "settings-alerts.png"
    win.grab().save(str(out))
    print("wrote", out)
