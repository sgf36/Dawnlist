"""Settings panel for connecting an email account (IMAP).

One account does three things, each the user's own: reading new job alerts
from ONE folder they choose (the daily source of postings), placing drafts in
their Drafts folder, and reading their Sent folder for tone of voice.

Follows the same layout and dependency-injection pattern as `KeyPanel` and
`LicencePanel` in `app/ui/settings.py`.
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from app.core.email_accounts import (
    PROVIDER_DEFAULTS, EmailAccount, Provider,
    delete_email_account, delete_email_password,
    load_email_account, read_email_password,
    save_email_account, store_email_password,
)
from app.i18n import tr
from app.ui.background import run_in_background
from app.ui.onboarding import reflow


_PROVIDER_LABELS = {
    Provider.ICLOUD: "iCloud",
    Provider.GMAIL: "Gmail",
    Provider.EXCHANGE: "Exchange / Outlook 365",
    Provider.GENERIC: "Other IMAP",
}


class EmailPanel(QWidget):
    """Configure the IMAP account: job alerts, drafts and tone of voice."""

    changed = Signal()

    def __init__(self, *, conn=None, folder_lister=None, parent=None):
        super().__init__(parent)
        self._conn = conn
        self._task = None
        self._folders_task = None
        if folder_lister is None:
            from app.feed.mailbox import list_folders as folder_lister
        self._list_folders = folder_lister

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        heading = QLabel(tr("settings.email_heading"))
        heading.setObjectName("stepHeading")
        layout.addWidget(heading)

        body = QLabel(reflow(tr("settings.email_body")))
        body.setObjectName("stepBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        # Provider
        prov_row = QHBoxLayout()
        prov_row.setSpacing(10)
        prov_label = QLabel(tr("settings.email_provider"))
        self.provider_combo = QComboBox()
        for p in Provider:
            self.provider_combo.addItem(_PROVIDER_LABELS[p], p.value)
        prov_row.addWidget(prov_label)
        prov_row.addWidget(self.provider_combo, 1)
        layout.addLayout(prov_row)

        # Email address
        self.email_field = QLineEdit()
        self.email_field.setObjectName("sentence")
        self.email_field.setPlaceholderText(tr("settings.email_address_placeholder"))
        layout.addWidget(self.email_field)

        # IMAP host / port
        server_row = QHBoxLayout()
        server_row.setSpacing(10)
        self.host_field = QLineEdit()
        self.host_field.setObjectName("sentence")
        self.host_field.setPlaceholderText(tr("settings.email_host_placeholder"))
        self.port_field = QLineEdit()
        self.port_field.setObjectName("sentence")
        self.port_field.setPlaceholderText("993")
        self.port_field.setMaximumWidth(80)
        server_row.addWidget(self.host_field, 1)
        server_row.addWidget(self.port_field)
        layout.addLayout(server_row)

        # Password (app-specific password)
        self.password_field = QLineEdit()
        self.password_field.setObjectName("sentence")
        self.password_field.setEchoMode(QLineEdit.Password)
        self.password_field.setPlaceholderText(
            tr("settings.email_password_placeholder"))
        layout.addWidget(self.password_field)

        # Status line
        self.stored = QLabel()
        self.stored.setObjectName("storedKey")
        layout.addWidget(self.stored)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.btn_test = QPushButton(tr("settings.email_test"))
        self.btn_test.setObjectName("secondary")
        self.btn_test.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.btn_save = QPushButton(tr("settings.email_save"))
        self.btn_save.setObjectName("primary")
        self.btn_save.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.btn_remove = QPushButton(tr("settings.email_remove"))
        self.btn_remove.setObjectName("secondary")
        self.btn_remove.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        btn_row.addWidget(self.btn_test)
        btn_row.addWidget(self.btn_save)
        btn_row.addWidget(self.btn_remove)
        layout.addLayout(btn_row)

        # Result feedback
        self.result = QLabel()
        self.result.setWordWrap(True)
        layout.addWidget(self.result)

        # --- The job-alert folder: where each day's postings come from -----
        alerts_heading = QLabel(tr("alerts.heading"))
        alerts_heading.setObjectName("stepHeading")
        layout.addWidget(alerts_heading)

        alerts_body = QLabel(reflow(tr("alerts.body")))
        alerts_body.setObjectName("stepBody")
        alerts_body.setWordWrap(True)
        layout.addWidget(alerts_body)

        folder_row = QHBoxLayout()
        folder_row.setSpacing(10)
        self.folder_combo = QComboBox()
        self.folder_combo.setEditable(True)
        self.folder_combo.setInsertPolicy(QComboBox.NoInsert)
        self.folder_combo.setPlaceholderText(tr("alerts.folder_placeholder"))
        self.folder_combo.setSizePolicy(QSizePolicy.Expanding,
                                        QSizePolicy.Fixed)
        self.btn_folders = QPushButton(tr("alerts.load_folders"))
        self.btn_folders.setObjectName("secondary")
        self.btn_folders.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.btn_folder_save = QPushButton(tr("alerts.use_folder"))
        self.btn_folder_save.setObjectName("primary")
        self.btn_folder_save.setSizePolicy(QSizePolicy.Preferred,
                                           QSizePolicy.Fixed)
        folder_row.addWidget(self.folder_combo, 1)
        folder_row.addWidget(self.btn_folders)
        folder_row.addWidget(self.btn_folder_save)
        layout.addLayout(folder_row)

        self.folder_state = QLabel()
        self.folder_state.setObjectName("storedKey")
        self.folder_state.setWordWrap(True)
        layout.addWidget(self.folder_state)
        layout.addStretch(1)

        # Signals
        self.provider_combo.currentIndexChanged.connect(self._provider_changed)
        self.btn_test.clicked.connect(self._test)
        self.btn_save.clicked.connect(self._save)
        self.btn_remove.clicked.connect(self._remove)
        self.btn_folders.clicked.connect(self.load_folders)
        self.btn_folder_save.clicked.connect(self.save_folder)

        from app.ui.settings import SETTINGS_STYLESHEET
        self.setStyleSheet(SETTINGS_STYLESHEET)
        self.refresh()

    def refresh(self) -> None:
        if self._conn is None:
            self.stored.setText("")
            self.btn_remove.setVisible(False)
            self.folder_state.setText("")
            return
        self._refresh_folder()
        account = load_email_account(self._conn)
        if account:
            self.stored.setText(
                tr("settings.email_stored", email=account.email))
            self.btn_remove.setVisible(True)
            idx = self.provider_combo.findData(account.provider.value)
            if idx >= 0:
                self.provider_combo.setCurrentIndex(idx)
            self.email_field.setText(account.email)
            self.host_field.setText(account.imap_host)
            self.port_field.setText(str(account.imap_port))
        else:
            self.stored.setText(tr("settings.email_none"))
            self.btn_remove.setVisible(False)

    def _provider_changed(self, _index: int) -> None:
        provider = Provider(self.provider_combo.currentData())
        defaults = PROVIDER_DEFAULTS.get(provider)
        if defaults and not self.host_field.text().strip():
            self.host_field.setText(defaults["imap_host"])
            self.port_field.setText(str(defaults["imap_port"]))
        elif defaults:
            self.host_field.setPlaceholderText(defaults["imap_host"])

    def _say(self, text: str, ok: bool) -> None:
        self.result.setObjectName("ok" if ok else "bad")
        self.result.setText(text)
        self.result.style().unpolish(self.result)
        self.result.style().polish(self.result)
        self.result.setVisible(bool(text))

    def _busy(self, on: bool) -> None:
        self.btn_test.setEnabled(not on)
        self.btn_save.setEnabled(not on)
        self.btn_remove.setEnabled(not on)

    def _read_fields(self) -> tuple[str, str, str, int, str]:
        """Return (provider_value, email, host, port, password)."""
        provider = self.provider_combo.currentData()
        email = self.email_field.text().strip()
        host = self.host_field.text().strip()
        try:
            port = int(self.port_field.text().strip() or "993")
        except ValueError:
            port = 993
        password = self.password_field.text()
        return provider, email, host, port, password

    def _test(self) -> None:
        provider, email, host, port, password = self._read_fields()
        if not email or not host:
            self._say(tr("settings.email_incomplete"), False)
            return
        if not password:
            if self._conn is not None:
                try:
                    password = read_email_password(email) or ""
                except Exception:
                    pass
            if not password:
                self._say(tr("settings.email_no_password"), False)
                return
        self._busy(True)
        self._say(tr("settings.email_testing"), True)

        def work():
            from app.core.email_client import check_connection
            return check_connection(host, port, email, password)

        self._task = run_in_background(
            work,
            on_done=self._tested,
            on_error=lambda exc: self._tested_error(str(exc)))

    def _tested(self, result) -> None:
        self._busy(False)
        if result.ok:
            if result.message:
                self._say(tr("settings.email_test_ok_folder",
                             folder=result.message), True)
            else:
                self._say(tr("settings.email_test_ok"), True)
        else:
            self._say(tr("settings.email_test_failed",
                         error=result.message), False)

    def _tested_error(self, msg: str) -> None:
        self._busy(False)
        self._say(tr("settings.email_test_failed", error=msg), False)

    def _save(self) -> None:
        provider_val, email, host, port, password = self._read_fields()
        if not email or not host:
            self._say(tr("settings.email_incomplete"), False)
            return
        if not password:
            if self._conn is not None:
                try:
                    password = read_email_password(email) or ""
                except Exception:
                    pass
        if not password:
            self._say(tr("settings.email_no_password"), False)
            return
        account = EmailAccount(
            provider=Provider(provider_val),
            email=email,
            imap_host=host,
            imap_port=port,
        )
        if self._conn is not None:
            save_email_account(self._conn, account)
        try:
            store_email_password(email, password)
        except Exception:
            self._say(tr("settings.email_store_failed"), False)
            return
        self.password_field.clear()
        self._say(tr("settings.email_saved"), True)
        self.refresh()
        self.changed.emit()

    def _remove(self) -> None:
        if self._conn is None:
            return
        account = load_email_account(self._conn)
        if account:
            delete_email_password(account.email)
        delete_email_account(self._conn)
        self.email_field.clear()
        self.host_field.clear()
        self.port_field.clear()
        self.password_field.clear()
        self._say(tr("settings.email_removed"), True)
        self.refresh()
        self.changed.emit()

    # ------------------------------------------------------------------
    # The job-alert folder
    # ------------------------------------------------------------------

    def _refresh_folder(self) -> None:
        from app.feed.mailbox import decode_folder_name, load_folder

        folder = load_folder(self._conn)
        has_account = load_email_account(self._conn) is not None
        self.btn_folders.setEnabled(has_account)
        self.btn_folder_save.setEnabled(has_account)
        if folder:
            self.folder_state.setText(tr("alerts.folder_set",
                                         folder=decode_folder_name(folder)))
            if self.folder_combo.findData(folder) < 0:
                self.folder_combo.addItem(decode_folder_name(folder), folder)
            self.folder_combo.setCurrentIndex(self.folder_combo.findData(folder))
        elif has_account:
            self.folder_state.setText(tr("alerts.folder_none"))
        else:
            self.folder_state.setText(tr("alerts.needs_account"))

    def load_folders(self) -> None:
        """List the account's folders, off the UI thread."""
        if self._conn is None:
            return
        account = load_email_account(self._conn)
        if account is None:
            self.folder_state.setText(tr("alerts.needs_account"))
            return
        try:
            password = read_email_password(account.email) or ""
        except Exception:  # noqa: BLE001
            password = ""
        if not password:
            self._say(tr("settings.email_no_password"), False)
            return
        self.btn_folders.setEnabled(False)
        self.folder_state.setText(tr("alerts.loading"))
        lister = self._list_folders

        def work():
            return lister(account.imap_host, account.imap_port,
                          account.email, password)

        self._folders_task = run_in_background(
            work, on_done=self._folders_loaded,
            on_error=lambda exc: self._folders_failed(str(exc)))

    def _folders_loaded(self, names) -> None:
        from app.feed.mailbox import decode_folder_name, load_folder

        self.btn_folders.setEnabled(True)
        current = load_folder(self._conn) if self._conn is not None else ""
        self.folder_combo.clear()
        for raw in names:
            self.folder_combo.addItem(decode_folder_name(raw), raw)
        index = self.folder_combo.findData(current) if current else -1
        self.folder_combo.setCurrentIndex(index)
        self.folder_state.setText(tr("alerts.loaded", count=len(names)))

    def _folders_failed(self, msg: str) -> None:
        self.btn_folders.setEnabled(True)
        self.folder_state.setText(tr("alerts.load_failed", error=msg))

    def save_folder(self) -> None:
        """Use the chosen folder. Never the inbox unless typed or picked."""
        from app.feed.mailbox import decode_folder_name, save_folder

        if self._conn is None:
            return
        index = self.folder_combo.currentIndex()
        typed = self.folder_combo.currentText().strip()
        raw = self.folder_combo.itemData(index) if index >= 0 else None
        if raw is None or (typed and typed != self.folder_combo.itemText(index)):
            raw = typed
        if not raw:
            self.folder_state.setText(tr("alerts.folder_none"))
            return
        save_folder(self._conn, raw)
        self.folder_state.setText(tr("alerts.folder_set",
                                     folder=decode_folder_name(raw)))
        self.changed.emit()
