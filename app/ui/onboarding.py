"""The onboarding screens: ingest, then the calibration gate.

The calibration screen is the one that matters, and it is designed against one
temptation: making the gate easy to get past. It is not a form to complete, it
is the step where the user's judgement is transferred into the brief, and a
user who clicks through it without disagreeing with anything has taught the
brief nothing.

So the Finish button stays disabled and **every** blocking reason is listed at
once, permanently visible — not revealed one at a time as each is cleared,
which makes a five-minute step feel endless and trains people to guess.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame,
                               QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem,
                               QProgressBar, QPushButton,
                               QPlainTextEdit, QRadioButton, QScrollArea, QSizePolicy,
                               QSpinBox, QStackedWidget, QTextBrowser,
                               QVBoxLayout, QWidget)

from app.i18n import tr
from app.ui.background import run_in_background
from app.onboarding.calibration import (MIN_DECIDED, CalibrationItem,
                                        CalibrationResult)
from app.onboarding.interview import ingest_guidance
from app.ui.review import CREAM, GOLD, GOLD_DEEP, INK, TEAL, TEAL_LIFTED

def VERDICT_CHOICES() -> list[tuple[str, str]]:
    """(stored value, label the user sees). Called rather than computed once,
    so switching locale re-reads the catalogue."""
    return [("strong", tr("onboarding.v.strong")),
            ("possible", tr("onboarding.v.possible")),
            ("rejected", tr("onboarding.v.rejected"))]


def verdict_label(value: str | None) -> str:
    """The label the user actually clicked, never the internal bucket value.

    "you say strong" leaks the storage vocabulary into a sentence the user
    reads; they clicked a button that said "Strong fit".
    """
    if not value:
        return ""
    return dict(VERDICT_CHOICES()).get(value, value)


def app_verdict_label(value: str | None) -> str:
    """How the APP's verdict is described, which is not how the user's is.

    The user's buttons are written in their voice ("Not for me"), and putting
    that phrasing in the app's mouth — "Dawnlist said not for me" — reads as
    nonsense. The two vocabularies are deliberately separate.
    """
    if not value:
        return ""
    return tr(f"onboarding.app.{value}")


def _stage_for_reading(paths: list[Path]) -> tuple[list[Path], Path]:
    """Copy user-selected files into the app container so a worker thread can
    read them after the sandbox's drag-and-drop grant has expired.

    In a Mac App Store sandbox the user-selected-file entitlement grants access
    during the event that delivered the file (drop or open-panel). The worker
    thread that parses the files runs later, outside that grant, and gets
    PermissionError. Copying on the main thread while the grant is still active
    puts the data somewhere the worker can always reach.

    Returns (staged_paths, staging_dir). The caller owns the staging dir.
    """
    import shutil
    import tempfile

    staging = Path(tempfile.mkdtemp(prefix="dawnlist-ingest-"))
    staged: list[Path] = []
    for src in paths:
        dest = staging / src.name
        n = 1
        while dest.exists():
            dest = staging / f"{src.stem}_{n}{src.suffix}"
            n += 1
        if _copy_contents(shutil, src, dest):
            staged.append(dest)
        else:
            staged.append(src)
    return staged, staging


def _copy_contents(shutil, src: Path, dest: Path) -> bool:
    """Copy the BYTES of `src` and nothing else.

    `shutil.copy2` also copies metadata, and on macOS that includes extended
    attributes. A CV downloaded from a browser or Google Docs carries
    `com.apple.quarantine` and `com.apple.provenance`, and writing those onto
    a new file is refused inside the App Sandbox. The refusal arrives AFTER
    the bytes were copied, as an OSError from `copystat`, so the old code threw
    away a perfectly good staged copy, fell back to the original path, and the
    worker thread (outside the drag-and-drop grant) then failed with
    PermissionError on the PDF and PackageNotFoundError on the .docx.
    Seen on a TestFlight build, 2026-10-04. `copyfile` copies content only, so
    there is nothing for the sandbox to refuse. The second attempt reads the
    bytes by hand for the case where even that is refused.
    """
    try:
        shutil.copyfile(src, dest)
        return True
    except OSError:
        pass
    try:
        with open(src, "rb") as fh:
            data = fh.read()
        dest.write_bytes(data)
        return True
    except OSError:
        return False


def _same_file(path) -> str:
    """One spelling of a path, so the same file added twice is one file.

    Case-folded via `normcase` because Windows treats CV.docx and cv.docx as
    the same document and would otherwise read it twice — which also doubles
    it in the corpus the factsheet is drafted from.
    """
    import os

    return os.path.normcase(os.path.abspath(str(path)))


def reflow(text: str) -> str:
    """Undo hard line breaks inside paragraphs, keep the paragraph breaks.

    Source strings are wrapped at ~78 characters for readability in the file.
    QLabel HONOURS those newlines, so the text renders at whatever width the
    source happened to use and ignores the pane it is in — which looks like a
    word-wrap bug and is not one. Blank lines are kept, because they separate
    paragraphs; single newlines are joined.

    This changes whitespace only. The wording is still shown verbatim.
    """
    paragraphs = [" ".join(part.split())
                  for part in re.split(r"\n\s*\n", text.strip())]
    return "\n\n".join(p for p in paragraphs if p).replace("**", "")


def country_items():
    """(code, 'CODE — Name') for every ISO 3166-1 alpha-2 territory Qt knows.

    Used by the Profile step and the Settings location picker. Built from
    QLocale so it stays current with the Qt release and never drifts from the
    platform's own locale database.

    Exported (no underscore) because ``settings.py`` imports it.
    """
    from PySide6.QtCore import QLocale
    seen: set[str] = set()
    items: list[tuple[str, str]] = []
    for locale in QLocale.matchingLocales(
            QLocale.AnyLanguage, QLocale.AnyScript, QLocale.AnyTerritory):
        territory = locale.territory()
        code = QLocale.territoryToCode(territory)
        if code and len(code) == 2 and code not in seen:
            seen.add(code)
            name = QLocale.territoryToString(territory)
            items.append((code, f"{code} — {name}"))
    return sorted(items, key=lambda x: x[1])


ONBOARDING_STYLESHEET = f"""
QLabel#stepHeading {{
    font-size: 19px;
    font-weight: 700;
    color: {TEAL};
}}
QLabel#stepBody {{ color: #45505a; }}

QFrame#dropZone {{
    border: 2px dashed #b9b3a6;
    border-radius: 10px;
    background: #faf8f4;
}}
QFrame#dropZoneActive {{
    border: 2px dashed {TEAL};
    border-radius: 10px;
    background: #eef4f2;
}}
QFrame#dropZone QLabel, QFrame#dropZoneActive QLabel {{
    background: transparent;
    color: #45505a;
}}

QFrame#blockers {{
    background: {GOLD_DEEP};
    border-radius: 6px;
}}
QFrame#blockers QLabel {{
    background: transparent;
    color: {CREAM};
}}
QFrame#blockersClear {{
    background: {TEAL};
    border-radius: 6px;
}}
QFrame#blockersClear QLabel {{
    background: transparent;
    color: {CREAM};
}}

QFrame#warnings {{
    background: #fdf6e9;
    border: 1px solid #e6d3ac;
    border-radius: 6px;
}}
QFrame#warnings QLabel {{ background: transparent; color: #6b5426; }}

QPushButton#quickMenu {{
    background: transparent;
    border: none;
    color: {INK};
    font-size: 20px;
    padding: 0 6px;
}}
QPushButton#quickMenu:hover {{ color: {TEAL}; }}
QPushButton#primary {{
    min-height: 34px;
    padding: 8px 22px;
    border-radius: 6px;
    border: 1px solid {TEAL};
    background: {TEAL};
    color: {CREAM};
    font-weight: 600;
}}
QPushButton#primary:hover {{ background: {TEAL_LIFTED}; }}
QPushButton#primary:disabled {{
    background: #d5d1c8;
    border-color: #c8c3b8;
    color: #8b8578;
}}
QPushButton#secondary {{
    min-height: 34px;
    padding: 8px 18px;
    border-radius: 6px;
    border: 1px solid #cfcabf;
    background: #ffffff;
    color: {INK};
}}
QPushButton#secondary:hover {{ background: #f4f1ea; }}

QFrame#verdictCard {{
    border: 1px solid #d8d4cc;
    border-radius: 8px;
    background: #ffffff;
}}
QLineEdit#sentence {{
    border: 1px solid #cfcabf;
    border-radius: 5px;
    padding: 7px 9px;
}}
QLineEdit#sentence[needed="true"] {{ border: 1px solid {GOLD_DEEP}; }}
QLineEdit:read-only {{
    background: #f4f1ea;
    color: #6b7480;
    border: 1px solid #e2ddd5;
}}
QPlainTextEdit:read-only, QPlainTextEdit[readOnly="true"] {{
    background: #f4f1ea;
    color: #6b7480;
    border: 1px solid #e2ddd5;
}}
QLabel#yourVerdict {{ color: #6b7480; }}
QLabel#disagreement {{
    color: {GOLD_DEEP};
    font-weight: 600;
}}
"""


class DropZone(QFrame):
    """Drag CVs onto the app. The same gesture the alert-email import uses."""

    files_dropped = Signal(list)

    def __init__(self, parent=None, *, hint: str | None = None):
        super().__init__(parent)
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(120)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        label = QLabel(hint or tr("onboarding.drop_hint"))
        label.setAlignment(Qt.AlignCenter)
        label.setWordWrap(True)
        layout.addWidget(label)

    def _set_active(self, active: bool) -> None:
        self.setObjectName("dropZoneActive" if active else "dropZone")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event):  # noqa: N802 - Qt naming
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._set_active(True)

    def dragLeaveEvent(self, event):  # noqa: N802
        self._set_active(False)

    def dropEvent(self, event):  # noqa: N802
        self._set_active(False)
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls()
                 if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()


def _cv_file_filter() -> str:
    """Built from the suffixes the extractor accepts, so the dialog cannot
    offer a type that is refused on the next line."""
    from app.onboarding.extract import SUPPORTED_SUFFIXES

    patterns = " ".join(sorted("*" + suffix for suffix in SUPPORTED_SUFFIXES))
    return f"{tr('onboarding.choose_files_filter')} ({patterns})"


def _choose_files(parent, title: str, file_filter: str) -> list[str]:
    from PySide6.QtWidgets import QFileDialog

    chosen, _selected_filter = QFileDialog.getOpenFileNames(
        parent, title, "", file_filter)
    return list(chosen)


class IngestPage(QWidget):
    """Step one: the CV corpus.

    DRAG AND DROP WAS THE ONLY WAY IN. That is fine until it is not: a file
    manager and the window have to be visible at once, which rules out a
    maximised window, a remote session and anyone who cannot drag. The button
    is the same gesture without the dexterity.

    Files ACCUMULATE. Dropping a second batch used to replace the first, so
    somebody adding their old CVs one folder at a time silently lost the ones
    before — and the guidance above the drop zone asks for exactly that.
    """

    files_added = Signal(list)
    files_removed = Signal(list)

    def __init__(self, *, picker=None, parent=None):
        super().__init__(parent)
        #: `picker(parent, title, filter) -> [paths]`, injected so a test can
        #: choose files without a modal dialog nobody is there to dismiss.
        self._picker = picker or _choose_files
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        heading = QLabel(tr("onboarding.ingest_heading"))
        heading.setObjectName("stepHeading")
        layout.addWidget(heading)

        # The guidance is shown VERBATIM. Both sentences are load-bearing:
        # users hand over a single tidied CV and lose exactly the history the
        # screen needs.
        body = QLabel(reflow(ingest_guidance()))
        body.setObjectName("stepBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        self.drop = DropZone()
        self.drop.files_dropped.connect(self.files_added)
        layout.addWidget(self.drop)

        buttons = QHBoxLayout()
        self.btn_choose = QPushButton(tr("onboarding.choose_files"))
        self.btn_choose.setObjectName("secondary")
        self.btn_choose.clicked.connect(self._choose)
        self.btn_remove = QPushButton(tr("onboarding.remove_file"))
        self.btn_remove.setObjectName("secondary")
        self.btn_remove.setEnabled(False)
        self.btn_remove.clicked.connect(self._remove)
        buttons.addWidget(self.btn_choose)
        buttons.addWidget(self.btn_remove)
        buttons.addStretch(1)
        self.status = QLabel()
        self.status.setObjectName("stepBody")
        buttons.addWidget(self.status)
        layout.addLayout(buttons)

        self.files = QListWidget()
        self.files.setMaximumHeight(140)
        self.files.setSelectionMode(QListWidget.ExtendedSelection)
        self.files.itemSelectionChanged.connect(
            lambda: self.btn_remove.setEnabled(
                bool(self.files.selectedItems())))
        layout.addWidget(self.files)

        self.warnings = QFrame()
        self.warnings.setObjectName("warnings")
        wl = QVBoxLayout(self.warnings)
        wl.setContentsMargins(14, 10, 14, 10)
        self.warnings_label = QLabel()
        self.warnings_label.setWordWrap(True)
        wl.addWidget(self.warnings_label)
        self.warnings.hide()
        layout.addWidget(self.warnings)

        layout.addStretch(1)
        self.setStyleSheet(ONBOARDING_STYLESHEET)

    def _choose(self) -> None:
        chosen = self._picker(self, tr("onboarding.choose_files_title"),
                              _cv_file_filter())
        if chosen:
            self.files_added.emit([Path(c) for c in chosen])

    def _remove(self) -> None:
        """A file added by mistake — the wrong Jones, a colleague's CV — must
        be removable, or the only way out is to start setup again."""
        removed = [item.data(Qt.UserRole) for item in self.files.selectedItems()]
        if removed:
            self.files_removed.emit([Path(r) for r in removed])

    def set_files(self, paths) -> None:
        """The files the user has added, readable or not.

        Everything dropped is listed, because the row is also how a file is
        removed and an unreadable one is exactly what somebody wants to take
        out. Which of them could be READ is reported in the warnings.
        """
        self.files.clear()
        for path in paths:
            item = QListWidgetItem(Path(path).name)
            item.setData(Qt.UserRole, str(path))
            item.setToolTip(str(path))
            self.files.addItem(item)

    def set_reading(self, reading: bool) -> None:
        """Reading a corpus of CVs takes seconds and runs on a worker thread,
        so the screen has to say it is happening — and must not accept another
        batch while the first is still being read."""
        self.status.setText(tr("onboarding.reading_files") if reading else "")
        self.btn_choose.setEnabled(not reading)
        self.drop.setAcceptDrops(not reading)

    def show_warnings(self, warnings: list[str]) -> None:
        if warnings:
            # Named files, so the user knows WHICH document was not read.
            self.warnings_label.setText("• " + "\n• ".join(warnings))
            self.warnings.show()
        else:
            self.warnings.hide()

    def show_corpus(self, names: list[str], warnings: list[str]) -> None:
        """Names only, for callers that hold no paths — the render tools and
        the tests. The wizard uses `set_files`, which keeps the path on each
        row so that row can be removed."""
        self.files.clear()
        self.files.addItems(names)
        self.show_warnings(warnings)


@dataclass
class _ItemWidgets:
    item: CalibrationItem
    group: QButtonGroup
    sentence: QLineEdit
    disagreement: QLabel


class CalibrationPage(QWidget):
    """Step two: the gate.

    Ten live postings, the app's verdict on each, and the user's correction —
    with the sentence that would have got it right.
    """

    changed = Signal()
    finished = Signal()
    review_searches = Signal()
    #: Job-alert emails dropped on the gate when it had too few postings.
    alerts_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._widgets: list[_ItemWidgets] = []
        #: Why the feed could not be reached, when that is why the sample is
        #: short. Set from the sample in `load`.
        self._no_feed: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        heading = QLabel(tr("onboarding.calibration_heading"))
        heading.setObjectName("stepHeading")
        layout.addWidget(heading)

        body = QLabel(reflow(tr("onboarding.calibration_body")))
        body.setObjectName("stepBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        self.blockers = QFrame()
        self.blockers.setObjectName("blockers")
        bl = QVBoxLayout(self.blockers)
        bl.setContentsMargins(14, 10, 14, 10)
        self.blockers_label = QLabel()
        self.blockers_label.setWordWrap(True)
        bl.addWidget(self.blockers_label)
        self._cal_busy = QProgressBar()
        self._cal_busy.setRange(0, 0)
        self._cal_busy.setTextVisible(False)
        self._cal_busy.setMaximumWidth(140)
        self._cal_busy.hide()
        bl.addWidget(self._cal_busy)
        layout.addWidget(self.blockers)

        # "Review your searches" — shown only when calibration cannot proceed
        # because of empty/insufficient sample, so the user has a way back
        # instead of a dead end.
        self._btn_review = QPushButton(tr("onboarding.calibration_review_btn"))
        self._btn_review.setObjectName("secondary")
        self._btn_review.clicked.connect(self.review_searches)
        self._btn_review.hide()
        layout.addWidget(self._btn_review)

        # Somebody with no mailbox connected can still calibrate: dropping a
        # few job-alert emails here gives the gate real postings to show.
        # Shown only when the sample is short, beside the reason.
        self.alerts_drop = DropZone(hint=tr("onboarding.alerts_drop_hint"))
        self.alerts_drop.setMinimumHeight(80)
        self.alerts_drop.files_dropped.connect(self.alerts_dropped)
        self.alerts_drop.hide()
        layout.addWidget(self.alerts_drop)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self._holder = QWidget()
        self._holder_layout = QVBoxLayout(self._holder)
        self._holder_layout.setContentsMargins(0, 0, 8, 0)
        self._holder_layout.setSpacing(10)
        self.scroll.setWidget(self._holder)
        layout.addWidget(self.scroll, 1)

        actions = QHBoxLayout()
        # Separated from the scrolling list, so the button does not read as
        # floating over the last card.
        actions.setContentsMargins(0, 8, 0, 0)
        self.btn_finish = QPushButton(tr("onboarding.finish"))
        self.btn_finish.setObjectName("primary")
        self.btn_finish.setEnabled(False)
        self.btn_finish.clicked.connect(self.finished)
        actions.addStretch(1)
        actions.addWidget(self.btn_finish)
        layout.addLayout(actions)

        self.setStyleSheet(ONBOARDING_STYLESHEET)

    # -- population --------------------------------------------------------
    def set_loading(self) -> None:
        """Fetching live postings takes a round trip per search and then an
        assessment of every one of them. It runs on a worker thread, so this is
        the screen saying so rather than the window going grey."""
        self._clear_cards()
        self._no_feed = None
        self.blockers.setObjectName("blockers")
        self.blockers_label.setText(tr("onboarding.calibration_fetching"))
        self._cal_busy.show()
        self.blockers.style().unpolish(self.blockers)
        self.blockers.style().polish(self.blockers)
        self.btn_finish.setEnabled(False)

    def load_failed(self, reason: str) -> None:
        """The fetch itself broke. SHOWN, never swallowed into an empty list
        that reads as a quiet market — and the user still leaves setup, because
        there is nothing on this screen for them to act on."""
        self._clear_cards()
        self._no_feed = None
        self.blockers.setObjectName("blockers")
        self.blockers_label.setText(
            tr("onboarding.calibration_failed", reason=reason))
        self._cal_busy.hide()
        self.blockers.style().unpolish(self.blockers)
        self.blockers.style().polish(self.blockers)
        self.btn_finish.setEnabled(True)

    def _clear_cards(self) -> None:
        while self._holder_layout.count():
            entry = self._holder_layout.takeAt(0)
            if entry.widget():
                entry.widget().deleteLater()
        self._widgets.clear()

    def load(self, items: list[CalibrationItem]) -> None:
        # `no_feed` rides on the sample itself (see CalibrationSample), so a
        # caller that hands over a plain list — every test, and the render
        # tools — behaves exactly as before.
        self._no_feed = getattr(items, "no_feed", None)
        self._cal_busy.hide()
        self._clear_cards()

        for item in items:
            self._holder_layout.addWidget(self._card(item))
        self._holder_layout.addStretch(1)
        self._refresh()

    def _card(self, item: CalibrationItem) -> QFrame:
        card = QFrame()
        card.setObjectName("verdictCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel(f"{item.title} — {item.company}")
        tf = QFont()
        tf.setBold(True)
        title.setFont(tf)
        title.setWordWrap(True)
        layout.addWidget(title)

        if item.description and item.description.strip():
            desc_text = item.description.strip()
            desc_label = QLabel(desc_text[:600]
                                + ("…" if len(desc_text) > 600 else ""))
            desc_label.setWordWrap(True)
            desc_label.setStyleSheet(
                "color:#45505a;font-size:12px;padding:4px 0 0 0;"
                "border-top:1px solid #e0dcd4;margin-top:2px;")
            desc_label.hide()
            toggle = QPushButton(tr("onboarding.desc_show"))
            toggle.setFlat(True)
            toggle.setCursor(Qt.CursorShape.PointingHandCursor)
            toggle.setStyleSheet(
                f"color:{TEAL_LIFTED};font-size:12px;text-align:left;"
                "padding:0;border:none;")

            def _make_toggle(btn, lbl):
                def _toggle():
                    showing = lbl.isVisible()
                    lbl.setVisible(not showing)
                    btn.setText(tr("onboarding.desc_hide")
                                if not showing
                                else tr("onboarding.desc_show"))
                return _toggle
            toggle.clicked.connect(_make_toggle(toggle, desc_label))
            layout.addWidget(toggle)
            layout.addWidget(desc_label)

        verdict = QLabel(tr("onboarding.app_said",
                            verdict=app_verdict_label(item.app_verdict),
                            reason=item.app_reason))
        verdict.setWordWrap(True)
        verdict.setStyleSheet("color:#45505a;")
        layout.addWidget(verdict)

        row = QHBoxLayout()
        row.setSpacing(14)
        yours = QLabel(tr("onboarding.your_verdict"))
        yours.setObjectName("yourVerdict")
        row.addWidget(yours)
        group = QButtonGroup(card)
        for value, label in VERDICT_CHOICES():
            btn = QRadioButton(label)
            btn.setProperty("verdict", value)
            if item.user_verdict == value:
                btn.setChecked(True)
            group.addButton(btn)
            row.addWidget(btn)
        row.addStretch(1)
        layout.addLayout(row)

        disagreement = QLabel()
        disagreement.setObjectName("disagreement")
        disagreement.setWordWrap(True)
        disagreement.hide()
        layout.addWidget(disagreement)

        sentence = QLineEdit(item.brief_sentence)
        sentence.setObjectName("sentence")
        # The spec's own phrasing. It stops the user editing the conversation —
        # a fix that evaporates — and makes them edit the brief, which persists.
        sentence.setPlaceholderText(tr("onboarding.sentence_placeholder"))
        layout.addWidget(sentence)

        widgets = _ItemWidgets(item=item, group=group, sentence=sentence,
                               disagreement=disagreement)
        self._widgets.append(widgets)

        group.buttonToggled.connect(lambda *_: self._sync(widgets))
        sentence.textChanged.connect(lambda *_: self._sync(widgets))
        self._sync(widgets, refresh=False)
        return card

    # -- state -------------------------------------------------------------
    def _sync(self, widgets: _ItemWidgets, *, refresh: bool = True) -> None:
        checked = widgets.group.checkedButton()
        widgets.item.user_verdict = (checked.property("verdict")
                                     if checked else None)
        widgets.item.brief_sentence = widgets.sentence.text()

        # The sentence box only matters when the user has disagreed — showing
        # it as required on every card would be noise.
        needed = widgets.item.needs_sentence
        widgets.sentence.setProperty("needed", "true" if needed else "false")
        widgets.sentence.style().unpolish(widgets.sentence)
        widgets.sentence.style().polish(widgets.sentence)
        widgets.sentence.setVisible(widgets.item.disagreed)

        # Naming the disagreement is what makes the sentence box make sense.
        # Without it the box reads as "justify your answer", which is not what
        # it is for: the app and the user disagree, and the sentence is how the
        # brief learns the difference.
        if widgets.item.disagreed:
            widgets.disagreement.setText(tr(
                "onboarding.disagreement",
                app=app_verdict_label(widgets.item.app_verdict),
                user=verdict_label(widgets.item.user_verdict)))
        widgets.disagreement.setVisible(widgets.item.disagreed)

        if refresh:
            self._refresh()

    @property
    def has_decisions(self) -> bool:
        """Anything on this screen the user would lose if it were reloaded."""
        return any(w.item.decided or w.item.brief_sentence.strip()
                   for w in self._widgets)

    def result(self) -> CalibrationResult:
        return CalibrationResult(items=[w.item for w in self._widgets],
                                 no_feed=self._no_feed)

    def _refresh(self) -> None:
        result = self.result()
        reasons = result.blocking_reasons()
        if result.sample_unavailable:
            # Say what happened and let them through. Calibration runs on a
            # later morning once a search is switched on; being unable to
            # finish setup at all is the worse failure by a wide margin.
            #
            # WHICH "what happened" matters: blaming a quiet market for an
            # unpaid subscription sends the user to check searches that were
            # never the problem.
            self.blockers.setObjectName("blockers")
            n = len(result.items)
            if result.no_feed:
                self.blockers_label.setText(
                    tr("onboarding.calibration_no_feed", reason=result.no_feed))
            elif n == 0:
                self.blockers_label.setText(
                    tr("onboarding.calibration_skipped_zero"))
            else:
                self.blockers_label.setText(
                    tr("onboarding.calibration_skipped_few", count=n,
                       needed=MIN_DECIDED))
            self._btn_review.show()
            self.alerts_drop.show()
        elif reasons:
            self._btn_review.hide()
            self.alerts_drop.hide()
            self.blockers.setObjectName("blockers")
            # Every reason at once. Revealing them one at a time makes a
            # five-minute step feel endless and trains people to guess.
            self.blockers_label.setText("• " + "\n• ".join(reasons))
        else:
            self._btn_review.hide()
            self.blockers.setObjectName("blockersClear")
            text = tr("onboarding.ready")
            if result.low_signal:
                text += " " + tr("onboarding.low_signal")
            self.blockers_label.setText(text)
        self.blockers.style().unpolish(self.blockers)
        self.blockers.style().polish(self.blockers)
        # `can_finish`, not `passed`: an unreachable feed must not trap anyone
        # on the last screen, but it must not be recorded as a calibration
        # either. See CalibrationResult.can_finish.
        self.btn_finish.setEnabled(result.can_finish)
        self.changed.emit()


# ---- Seniority choices for the profile step, ordered from the bottom up.
# The indices are used in snapshot/restore, so appending is safe but
# reordering is not.
def _seniority_labels():
    """Called at widget-build time so a locale switch re-reads the catalogue."""
    return [
        tr("onboarding.seniority.analyst"),
        tr("onboarding.seniority.senior_analyst"),
        tr("onboarding.seniority.manager"),
        tr("onboarding.seniority.senior_manager"),
        tr("onboarding.seniority.head_of"),
        tr("onboarding.seniority.director"),
        tr("onboarding.seniority.vp"),
    ]

# Kept for backward compatibility with snapshot/restore index mapping.
# The ORDER must never change; append only.
SENIORITY_LABELS = [
    "Analyst / Junior",
    "Senior Analyst / Associate",
    "Senior Associate / Manager",
    "Senior Manager / Lead / Principal",
    "Head of (smaller org)",
    "Director / Associate Director",
    "VP / Senior Director / C-suite",
]


class ProfilePage(QWidget):
    """The structured interview: fixed questions the model cannot skip.

    THE STEP WHOSE ABSENCE CAUSED THE GREYED-OUT SEARCHES. Without it, the
    location came from model extraction of free text, which silently returned
    nothing when the aim box did not name a city. A search with no location
    looks across the whole world and pays for every posting, so the searches
    page disabled everything — and the user had no idea what went wrong.

    Five questions, all short, all stored as structured data that feeds the
    SearchScope and the model's brief-drafting context:

      1. Where must the role be based? (city + country code)
      2. What seniority band are you targeting? (dropdown)
      3. Permanent, contract or either? (radio buttons)
      4. Salary floor? (optional number, £/$/€)
      5. Employers to exclude? (comma-separated text)

    The aim box stays on the NEXT step for free-form intent that structured
    fields cannot capture. This step captures what a form CAN capture, so the
    model does not have to guess it from prose — and so the location is never
    missing.
    """

    changed = Signal()

    def __init__(self, *, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 8)
        layout.setSpacing(14)

        heading = QLabel(tr("onboarding.profile_heading"))
        heading.setObjectName("stepHeading")
        layout.addWidget(heading)

        body = QLabel(reflow(tr("onboarding.profile_body")))
        body.setObjectName("stepBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        # ---- 1. Location ----
        loc_label = QLabel(tr("onboarding.profile_location"))
        loc_label.setFont(self._bold())
        layout.addWidget(loc_label)

        loc_row = QHBoxLayout()
        self.city = QLineEdit()
        self.city.setPlaceholderText(tr("onboarding.profile_city_placeholder"))
        self.city.textChanged.connect(lambda: self.changed.emit())
        loc_row.addWidget(self.city, 2)

        self.country = QComboBox()
        self.country.setEditable(True)
        self.country.setInsertPolicy(QComboBox.NoInsert)
        self.country.setMaximumWidth(240)
        for code, display in country_items():
            self.country.addItem(display, userData=code)
        # Type-to-filter: typing "uni" shows "GB — United Kingdom" etc.
        completer = self.country.completer()
        if completer is not None:
            completer.setFilterMode(Qt.MatchContains)
            completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.country.setCurrentIndex(-1)
        self.country.setPlaceholderText(
            tr("onboarding.profile_country_placeholder"))
        self.country.currentIndexChanged.connect(lambda: self.changed.emit())
        self.country.lineEdit().textEdited.connect(lambda: self.changed.emit())
        loc_row.addWidget(self.country)

        self._country_hint = QLabel()
        self._country_hint.setStyleSheet("color:#b5533a; font-size:12px;")
        self._country_hint.hide()
        layout.addLayout(loc_row)
        layout.addWidget(self._country_hint)

        # ---- 2. Seniority ----
        sen_label = QLabel(tr("onboarding.profile_seniority"))
        sen_label.setFont(self._bold())
        layout.addWidget(sen_label)

        self.seniority = QComboBox()
        self.seniority.addItem(tr("onboarding.profile_seniority_any"))
        for label in _seniority_labels():
            self.seniority.addItem(label)
        self.seniority.currentIndexChanged.connect(lambda: self.changed.emit())
        layout.addWidget(self.seniority)

        # ---- 3. Contract type ----
        contract_label = QLabel(tr("onboarding.profile_contract"))
        contract_label.setFont(self._bold())
        layout.addWidget(contract_label)

        contract_row = QHBoxLayout()
        self.contract_group = QButtonGroup(self)
        self.contract_permanent = QRadioButton(
            tr("onboarding.profile_permanent"))
        self.contract_contract = QRadioButton(
            tr("onboarding.profile_contract_only"))
        self.contract_either = QRadioButton(
            tr("onboarding.profile_either"))
        self.contract_either.setChecked(True)
        self.contract_group.addButton(self.contract_permanent, 0)
        self.contract_group.addButton(self.contract_contract, 1)
        self.contract_group.addButton(self.contract_either, 2)
        self.contract_group.idClicked.connect(lambda: self.changed.emit())
        contract_row.addWidget(self.contract_permanent)
        contract_row.addWidget(self.contract_contract)
        contract_row.addWidget(self.contract_either)
        contract_row.addStretch(1)
        layout.addLayout(contract_row)

        # ---- 4. Salary floor ----
        sal_label = QLabel(tr("onboarding.profile_salary"))
        sal_label.setFont(self._bold())
        layout.addWidget(sal_label)

        sal_row = QHBoxLayout()
        self.salary_currency = QComboBox()
        self.salary_currency.addItems(["£", "$", "€"])
        self.salary_currency.setMaximumWidth(60)
        sal_row.addWidget(self.salary_currency)

        self.salary_floor = QSpinBox()
        self.salary_floor.setRange(0, 999_999)
        self.salary_floor.setSingleStep(5000)
        self.salary_floor.setSpecialValueText(
            tr("onboarding.profile_salary_any"))
        self.salary_floor.valueChanged.connect(lambda: self.changed.emit())
        sal_row.addWidget(self.salary_floor, 1)
        layout.addLayout(sal_row)

        # ---- 5. Excluded employers ----
        excl_label = QLabel(tr("onboarding.profile_exclude"))
        excl_label.setFont(self._bold())
        layout.addWidget(excl_label)

        self.excluded = QLineEdit()
        self.excluded.setPlaceholderText(
            tr("onboarding.profile_exclude_placeholder"))
        self.excluded.textChanged.connect(lambda: self.changed.emit())
        layout.addWidget(self.excluded)

        layout.addStretch(1)

    @staticmethod
    def _bold() -> QFont:
        f = QFont()
        f.setBold(True)
        return f

    def _country_code(self) -> str:
        """The two-letter ISO code from the dropdown, or from raw typed text."""
        # Selected from the dropdown list — the stored userData is the code.
        data = self.country.currentData()
        if data and isinstance(data, str) and len(data) == 2:
            return data.upper()
        # Typed directly: might be "GB" or "GB — United Kingdom".
        text = self.country.currentText().strip()
        if re.match(r"^[A-Za-z]{2}$", text):
            return text.upper()
        if " — " in text:
            candidate = text.split(" — ")[0].strip()
            if re.match(r"^[A-Za-z]{2}$", candidate):
                return candidate.upper()
        return ""

    @property
    def has_location(self) -> bool:
        """True when at least a valid country code is given.

        Must match the same regex that SearchScope.from_parts uses, or the
        gate passes but the scope is silently empty — reproducing the exact
        greyed-out-searches bug this step was built to prevent.
        """
        code = self._country_code()
        valid = bool(code and re.match(r"^[A-Za-z]{2}$", code))
        # Show or hide the validation hint.
        if self.country.currentText().strip() and not valid:
            self._country_hint.setText(
                tr("onboarding.profile_country_hint"))
            self._country_hint.show()
        else:
            self._country_hint.hide()
        return valid

    def snapshot(self) -> dict:
        """Plain data for the draft save."""
        return {
            "city": self.city.text().strip(),
            "country": self._country_code(),
            "seniority_index": self.seniority.currentIndex(),
            "contract_type": self.contract_group.checkedId(),
            "salary_currency": self.salary_currency.currentText(),
            "salary_floor": self.salary_floor.value(),
            "excluded": self.excluded.text().strip(),
        }

    def restore(self, data: dict) -> None:
        """Put back saved profile data."""
        self.city.setText(data.get("city", ""))
        code = data.get("country", "")
        idx = self.country.findData(code)
        if idx >= 0:
            self.country.setCurrentIndex(idx)
        elif code:
            self.country.setEditText(code)
        idx = data.get("seniority_index", 0)
        if 0 <= idx < self.seniority.count():
            self.seniority.setCurrentIndex(idx)
        cid = data.get("contract_type", 2)
        btn = self.contract_group.button(cid)
        if btn is not None:
            btn.setChecked(True)
        cur = data.get("salary_currency", "£")
        ci = self.salary_currency.findText(cur)
        if ci >= 0:
            self.salary_currency.setCurrentIndex(ci)
        self.salary_floor.setValue(data.get("salary_floor", 0))
        self.excluded.setText(data.get("excluded", ""))

    def as_scope_parts(self) -> dict:
        """The fields that feed SearchScope.from_parts."""
        country = self._country_code()
        city = self.city.text().strip()
        contract = self.contract_group.checkedId()
        excluded = [e.strip() for e in self.excluded.text().split(",")
                    if e.strip()]
        parts = {}
        if country:
            parts["countries"] = [country]
        if city:
            parts["cities"] = [city]
        if contract == 0:
            parts["employment_types"] = ["full_time"]
        elif contract == 1:
            parts["employment_types"] = ["contract"]
        if excluded:
            parts["exclude_companies"] = excluded
        return parts

    def as_context(self) -> str:
        """A plain-English summary for the model's brief-drafting context.

        Fed alongside the CVs so the model does not have to guess what the
        user told us through structured fields.
        """
        lines = []
        city = self.city.text().strip()
        country = self.country.text().strip().upper()
        if city and country:
            lines.append(f"Location: {city}, {country}")
        elif country:
            lines.append(f"Location: {country}")

        idx = self.seniority.currentIndex()
        if idx > 0:
            lines.append(f"Target seniority: {SENIORITY_LABELS[idx - 1]}")

        contract = self.contract_group.checkedId()
        if contract == 0:
            lines.append("Contract type: permanent / full-time only")
        elif contract == 1:
            lines.append("Contract type: contract / interim only")

        sal = self.salary_floor.value()
        if sal > 0:
            cur = self.salary_currency.currentText()
            lines.append(f"Salary floor: {cur}{sal:,}")

        excluded = self.excluded.text().strip()
        if excluded:
            lines.append(f"Excluded employers: {excluded}")

        return "\n".join(lines) if lines else ""


class InterviewPage(QWidget):
    """Step four: the factsheet and the fit brief, drafted from the CVs.

    The user CORRECTS a draft rather than composing from a blank page. That is
    the whole design: people under-report their own experience when asked to
    write it out, and over-claim when asked to justify it. A draft they can
    argue with produces a better factsheet than either.

    The two documents are kept apart on screen as well as in storage, because
    they answer different questions. The factsheet governs what may be SAID;
    the brief governs what gets SURFACED. Merging them is how an ambition
    quietly becomes a claim.
    """

    drafted = Signal()
    #: Anything that changes whether this step is finished: the documents, and
    #: whether a draft is currently running. The wizard's Next reads it, so a
    #: step whose documents are empty cannot be walked past.
    changed = Signal()
    #: The user clicked "History" — the host shows the change log.
    history_requested = Signal()

    def __init__(self, *, drafter=None, titler=None, parent=None):
        super().__init__(parent)
        #: True while a draft is on a worker thread. Leaving mid-draft would
        #: record the empty documents on screen and throw away the answer.
        self.drafting = False
        #: `titler(text, brief) -> plan`, where `plan.titles` is the list of
        #: search titles. Injected like the drafter so this widget
        #: neither holds a key nor knows what a model is.
        self._titler = titler
        #: (corpus, aim) -> (factsheet_md, brief_md, questions)
        self._draft = drafter
        self._questions: list[str] = []
        self._corpus = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        heading = QLabel(tr("onboarding.interview_heading"))
        heading.setObjectName("stepHeading")
        layout.addWidget(heading)

        body = QLabel(reflow(tr("onboarding.interview_body")))
        body.setObjectName("stepBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        # The aim, in the user's own words, BEFORE anything is drafted.
        #
        # Without it the brief is inferred from CVs alone, and a CV says what
        # someone has done rather than what they want next. Drafted that way
        # against a real corpus, the brief guessed at the target, the seniority
        # direction, the location, permanent versus contract and the salary
        # floor — and closed with six questions it had no way to answer. Five
        # of the six are one sentence from the person sitting in front of it.
        aim_label = QLabel(tr("onboarding.aim_label"))
        f = QFont()
        f.setBold(True)
        aim_label.setFont(f)
        layout.addWidget(aim_label)

        self.aim = QPlainTextEdit()
        self.aim.setObjectName("aimBox")
        self.aim.setPlaceholderText(tr("onboarding.aim_placeholder"))
        self.aim.setMaximumHeight(96)
        layout.addWidget(self.aim)

        row = QHBoxLayout()
        self.btn_draft = QPushButton(tr("onboarding.draft"))
        self.btn_draft.setObjectName("primary")
        self.btn_draft.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        row.addWidget(self.btn_draft)
        self.btn_history = QPushButton(tr("onboarding.history"))
        self.btn_history.setObjectName("secondary")
        self.btn_history.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.btn_history.hide()   # shown once any version has been saved
        row.addWidget(self.btn_history)
        self._draft_busy = QProgressBar()
        self._draft_busy.setRange(0, 0)
        self._draft_busy.setTextVisible(False)
        self._draft_busy.setMaximumWidth(140)
        self._draft_busy.hide()
        row.addWidget(self._draft_busy)
        self.status = QLabel()
        self.status.setObjectName("stepBody")
        row.addWidget(self.status, 1)
        layout.addLayout(row)

        # THE OPEN QUESTIONS, EACH WITH SOMEWHERE TO PUT THE ANSWER.
        #
        # These were one wall of bullets in a single QLabel, and `_questions`
        # was stored and then never read by anything. The app asked eight
        # things about the person sitting in front of it and discarded whatever
        # they would have said — which is worse than not asking, because it
        # reads as a form. A question with nowhere to put the answer is not a
        # question, it is a disclaimer.
        #
        # Answers are appended to the FACTSHEET, deliberately: the factsheet is
        # the only thing outreach may claim, so a correction that lands
        # anywhere else does not govern anything.
        self.questions = QLabel()
        self.questions.setObjectName("disagreement")
        self.questions.setWordWrap(True)
        self.questions.hide()
        layout.addWidget(self.questions)

        self._answer_rows: list[tuple[str, QLineEdit]] = []
        self._questions_form = QVBoxLayout()
        self._questions_form.setContentsMargins(0, 0, 0, 0)
        self._questions_form.setSpacing(4)
        holder = QWidget()
        holder.setLayout(self._questions_form)
        # Capped and scrollable: eight questions each with a box is taller than
        # the documents they are about, and pushing those off-screen would
        # trade one unreadable layout for another.
        self.questions_area = QScrollArea()
        self.questions_area.setObjectName("questionsArea")
        self.questions_area.setWidget(holder)
        self.questions_area.setWidgetResizable(True)
        self.questions_area.setMaximumHeight(210)
        self.questions_area.hide()
        layout.addWidget(self.questions_area)

        # A box you type into and nothing happens is a box you assume was
        # ignored. The answers were in fact read — on Next, invisibly — so the
        # only thing missing was telling the user, which is the whole job of
        # this button: it folds the answers into the factsheet ABOVE, where
        # they can see their own words land in the record that governs what
        # may later be said about them.
        self.btn_answers = QPushButton(tr("onboarding.submit_answers"))
        self.btn_answers.setObjectName("secondary")
        self.btn_answers.hide()
        self.btn_answers.clicked.connect(self._submit_answers)
        layout.addWidget(self.btn_answers)

        #: Questions already folded in, so neither the button nor `documents()`
        #: can add the same answer twice.
        self._merged: set[str] = set()
        #: Job titles for the searches step, computed off the UI thread.
        self.suggested_titles: list[str] = []
        #: The whole plan — titles, where, contract types, exclusions — or
        #: None until the background call has returned.
        self.suggested_plan = None
        self._titles_task = None
        #: Why the title suggestion failed, or None if it succeeded / not yet
        #: attempted. Read by SearchesPage to show the right message.
        self._titles_error: str | None = None

        split = QHBoxLayout()
        split.setSpacing(12)
        for title, attr in ((tr("onboarding.factsheet_label"), "factsheet"),
                            (tr("onboarding.brief_label"), "brief")):
            column = QVBoxLayout()
            label = QLabel(title)
            f = QFont()
            f.setBold(True)
            label.setFont(f)
            column.addWidget(label)
            editor = QPlainTextEdit()
            editor.setObjectName("docEditor")
            # Typing one in by hand counts: a failed draft must leave the step
            # completable, or a model outage becomes a wall.
            editor.textChanged.connect(self.changed)
            column.addWidget(editor, 1)
            setattr(self, attr, editor)
            split.addLayout(column, 1)
        layout.addLayout(split, 1)

        self.setStyleSheet(ONBOARDING_STYLESHEET + """
QPlainTextEdit#docEditor {
    border: 1px solid #cfcabf;
    border-radius: 6px;
    padding: 8px;
    font-family: Consolas, monospace;
}
QPlainTextEdit#aimBox {
    border: 1px solid #cfcabf;
    border-radius: 6px;
    padding: 8px;
}
""")
        self.btn_draft.clicked.connect(lambda: self.run_draft())
        self.btn_history.clicked.connect(self.history_requested.emit)

    def run_draft(self, corpus=None) -> None:
        """Draft both documents. Failures are shown, never swallowed.

        The corpus is remembered from the first call so the Draft button can
        re-run with a corrected aim — a first attempt whose brief guessed wrong
        should be one sentence away from a better one, not a restart.
        """
        if corpus is not None:
            self._corpus = corpus
        if not self._corpus:
            # SAY SO. Pressing the one primary button on the screen and having
            # nothing at all happen reads as a broken app; the user cannot see
            # that the step is waiting on files they never added.
            self.status.setText(tr("onboarding.draft_no_cvs"))
            return

        self.drafting = True
        self.btn_draft.setEnabled(False)
        self.status.setText(tr("onboarding.drafting"))
        self._draft_busy.setRange(0, 0)
        self._draft_busy.show()
        self.changed.emit()

        # OFF THE UI THREAD. This reads a corpus of CVs and then calls
        # Anthropic, which is tens of seconds. It used to run here, inline,
        # with a `self.status.repaint()` on the line above to force the
        # "reading your CVs" text out before everything stopped — so the
        # window went "(Not Responding)" for the whole draft, every time.
        #
        # Getting the please-wait text painted before you stop answering the OS
        # is not the same as not stopping. Store Policy 10.4.2 requires the
        # product to "continue to run and remain responsive to user input".
        aim = self.aim.toPlainText().strip()
        corpus = self._corpus
        self._draft_task = run_in_background(
            lambda: self._draft(corpus, aim),
            on_done=self._draft_done,
            on_error=self._draft_error,
        )

    def _draft_done(self, result) -> None:
        """Back on the UI thread, with (factsheet, brief, questions)."""
        self.drafting = False
        self.btn_draft.setEnabled(True)
        self._draft_busy.hide()
        factsheet, brief, questions = result
        self.factsheet.setPlainText(factsheet)
        self.brief.setPlainText(brief)
        self._questions = questions
        self._show_questions(questions)
        # Start on the titles now, while the user reads the draft. By the time
        # they press Next the searches step has something to show, and nothing
        # had to block to get it.
        self.request_titles()
        self.status.setText(tr("onboarding.drafted"))
        self.drafted.emit()
        self.changed.emit()

    def _draft_error(self, exc) -> None:
        """The user can still write their own; a failed draft must not be a
        dead end, and it must not look like an empty one either."""
        self.drafting = False
        self.btn_draft.setEnabled(True)
        self._draft_busy.hide()
        self.status.setText(tr("onboarding.draft_failed", reason=str(exc)[:200]))
        self.changed.emit()

    def _show_questions(self, questions: list[str]) -> None:
        """One row per question: the question, and a box to answer it in."""
        while self._questions_form.count():
            item = self._questions_form.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._answer_rows = []

        self._merged = set()
        if not questions:
            self.questions.hide()
            self.questions_area.hide()
            self.btn_answers.hide()
            return

        self.questions.setText(tr("onboarding.open_questions"))
        self.questions.show()
        for question in questions:
            label = QLabel("• " + question)
            label.setObjectName("disagreement")
            label.setWordWrap(True)
            self._questions_form.addWidget(label)
            box = QLineEdit()
            box.setPlaceholderText(tr("onboarding.answer_placeholder"))
            box.textChanged.connect(self.changed)
            self._questions_form.addWidget(box)
            self._answer_rows.append((question, box))
        self.questions_area.show()
        self.btn_answers.show()
        self.btn_answers.setEnabled(True)

    def _submit_answers(self) -> None:
        """Fold the answers into the factsheet, and say what happened.

        Two things the user could not previously tell apart: an answer that
        was taken, and an answer that was ignored. Both looked identical —
        a box with text in it and no acknowledgement anywhere.

        The merge is instant and local. The searches are re-derived in the
        BACKGROUND from the aim plus these answers, because that is a model
        call and a model call on the UI thread is the freeze this module's
        `run_in_background` exists to prevent (Store Policy 10.4.2).
        """
        pending = [(q, a) for q, a in self.question_answers()
                   if q not in self._merged]
        if not pending:
            self.status.setText(tr("onboarding.answers_none"))
            return

        self.factsheet.setPlainText(self._with_answers(
            self.factsheet.toPlainText(), pending))
        self._merged.update(q for q, _a in pending)
        for question, box in self._answer_rows:
            if question in self._merged:
                box.setReadOnly(True)
        self.status.setText(tr("onboarding.answers_added",
                               count=len(pending)))
        self.btn_answers.setEnabled(False)
        self.request_titles()

    def request_titles(self) -> None:
        """Work out the search titles off the UI thread.

        Started when the draft lands and again when answers are submitted, so
        that by the time the user reaches the searches step the list is
        already there and no click has to wait for a network round trip.
        """
        if self._titler is None:
            return
        aim = self.aim.toPlainText()
        answers = "\n".join(f"{q} {a}" for q, a in self.question_answers())
        text = f"{aim}\n{answers}".strip()
        # The brief as well, because corrections such as "roles must be BASED
        # in London" are made in the brief, never in the aim box.
        brief = self.brief.toPlainText()
        if not text and not brief.strip():
            return
        titler = self._titler
        self._titles_task = run_in_background(
            lambda: titler(text, brief),
            on_done=self._titles_ready,
            on_error=self._titles_failed)

    def _titles_ready(self, plan) -> None:
        self.suggested_plan = plan
        self.suggested_titles = list(getattr(plan, "titles", plan) or [])
        self._titles_error = None

    def _titles_failed(self, exc) -> None:
        """The title suggestion failed. NOT swallowed: the searches step needs
        to tell the user why there are no suggestions, and offer them a way to
        add their own — instead of reading as 'you said nothing useful'."""
        import logging
        logging.getLogger(__name__).warning("title suggestion failed: %s", exc)
        self.suggested_titles = []
        self.suggested_plan = None
        self._titles_error = str(exc)[:200]

    @staticmethod
    def _with_answers(factsheet: str, answered) -> str:
        """The factsheet is the only thing outreach may claim from, so a
        correction that landed anywhere else would govern nothing."""
        lines = [tr("onboarding.clarifications_heading")]
        lines += [f"- {question} — {answer}" for question, answer in answered]
        return factsheet.rstrip() + "\n\n" + "\n".join(lines) + "\n"

    def snapshot(self) -> dict:
        """Everything the user has typed here, as plain data.

        The ANSWERS are included, and they are the reason this exists at all:
        the questions are regenerated by a model call that costs money, so
        losing the answers to them loses the money as well as the typing.
        """
        return {
            "aim": self.aim.toPlainText(),
            "factsheet": self.factsheet.toPlainText(),
            "brief": self.brief.toPlainText(),
            "questions": list(self._questions),
            "answers": {q: a for q, a in self.question_answers()},
            "merged": sorted(self._merged),
        }

    def restore(self, draft: dict) -> None:
        """Put back what `snapshot` recorded."""
        self.aim.setPlainText(draft.get("aim") or "")
        self.factsheet.setPlainText(draft.get("factsheet") or "")
        self.brief.setPlainText(draft.get("brief") or "")

        questions = list(draft.get("questions") or [])
        if not questions:
            return
        self._questions = questions
        self._show_questions(questions)
        answers = draft.get("answers") or {}
        for question, box in self._answer_rows:
            if answers.get(question):
                box.setText(answers[question])
        # Answers already folded into the factsheet must not be folded in
        # again by `documents()` — the same clarification twice, in the one
        # record outreach is allowed to quote from.
        self._merged = set(draft.get("merged") or [])
        for question, box in self._answer_rows:
            if question in self._merged:
                box.setReadOnly(True)

    def question_answers(self) -> list[tuple[str, str]]:
        """Only the questions actually answered. A blank box is not an answer,
        and must never reach the factsheet as one."""
        return [(q, box.text().strip())
                for q, box in self._answer_rows if box.text().strip()]

    def set_corpus(self, corpus) -> None:
        """Hand over the documents without spending anything yet."""
        self._corpus = corpus

    def documents(self) -> tuple[str, str]:
        """The factsheet carries any answers, because the factsheet is the only
        thing outreach may claim — a correction that landed anywhere else would
        govern nothing. Unanswered questions are simply dropped: an unanswered
        question is not a fact, and must not read as one later."""
        factsheet = self.factsheet.toPlainText()
        # Only what the button has NOT already folded in. Pressing it and then
        # pressing Next must not record the same clarification twice.
        answered = [(q, a) for q, a in self.question_answers()
                    if q not in self._merged]
        if answered:
            factsheet = self._with_answers(factsheet, answered)
        return factsheet, self.brief.toPlainText()

    @property
    def has_content(self) -> bool:
        return bool(self.factsheet.toPlainText().strip()
                    and self.brief.toPlainText().strip())


class SearchesPage(QWidget):
    """Switch on the searches that are actually searches.

    THE STEP WHOSE ABSENCE WAS THE BUG. Seeds are generated from the stated aim
    and arrive switched OFF on purpose — billing is per posting returned, so a
    seed nobody meant is money spent for nothing. But nothing ever offered to
    switch one ON, so a fresh install arrived at calibration with no enabled
    search, fetched nothing, and could not finish. The design assumed this
    screen existed. It did not, on any platform, in any shipped build.

    IT DOES NOT BLOCK. Requiring a tick here would replace one trap with
    another — a user whose seeds are all junk would be stuck again. Calibration
    no longer blocks either, so the worst case is a quiet first morning and a
    search switched on later from Settings.
    """

    changed = Signal()

    def __init__(self, *, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 8)
        layout.setSpacing(10)

        heading = QLabel(tr("onboarding.searches_heading"))
        heading.setObjectName("stepHeading")
        layout.addWidget(heading)

        body = QLabel(reflow(tr("onboarding.searches_body")))
        body.setObjectName("stepBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        # Titler failure banner — hidden until load() is told about an error.
        self._error_banner = QLabel()
        self._error_banner.setWordWrap(True)
        self._error_banner.setStyleSheet(
            f"background:{GOLD};color:{INK};padding:8px 12px;"
            "border-radius:6px;font-size:13px;")
        self._error_banner.hide()
        layout.addWidget(self._error_banner)

        self._rows: list[tuple[str, QCheckBox]] = []
        self._new_labels: list[tuple[str, list[str] | None, str]] = []
        self._where: str | None = None
        self._form = QVBoxLayout()
        self._form.setContentsMargins(0, 0, 0, 0)
        self._form.setSpacing(4)
        holder = QWidget()
        holder.setLayout(self._form)
        area = QScrollArea()
        area.setWidget(holder)
        area.setWidgetResizable(True)
        layout.addWidget(area, 1)

        # --- Add your own search ---
        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self._add_field = QLineEdit()
        self._add_field.setPlaceholderText(
            tr("onboarding.searches_add_placeholder"))
        self._add_field.returnPressed.connect(self._add_search)
        add_row.addWidget(self._add_field, 1)
        self._btn_add = QPushButton(tr("onboarding.searches_add_btn"))
        self._btn_add.setObjectName("secondary")
        self._btn_add.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self._btn_add.clicked.connect(self._add_search)
        add_row.addWidget(self._btn_add)
        layout.addLayout(add_row)

        type_row = QHBoxLayout()
        type_row.setSpacing(6)
        type_label = QLabel(tr("searches.match_in"))
        type_label.setObjectName("stepBody")
        type_row.addWidget(type_label)
        self._type_combo = QComboBox()
        self._type_combo.addItem(tr("searches.match_title"), "title")
        self._type_combo.addItem(tr("searches.match_both"), "both")
        self._type_combo.addItem(tr("searches.match_description"),
                                 "description")
        self._type_combo.currentIndexChanged.connect(self._type_changed)
        type_row.addWidget(self._type_combo)
        type_row.addStretch(1)
        layout.addLayout(type_row)

        self._dk_label = QLabel(tr("searches.dk_label"))
        self._dk_label.setObjectName("stepBody")
        self._dk_label.hide()
        layout.addWidget(self._dk_label)
        self._dk_field = QLineEdit()
        self._dk_field.setPlaceholderText(tr("searches.dk_placeholder"))
        self._dk_field.returnPressed.connect(self._add_search)
        self._dk_field.hide()
        layout.addWidget(self._dk_field)

        self.note = QLabel()
        self.note.setObjectName("stepBody")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

    def load(self, rows, where: str | None = None,
             titles_error: str | None = None) -> None:
        """`rows` is (label, titles, description_keywords, enabled), as `all_queries` returns.

        `where` is the place every search looks. Blank means setup found none,
        and then nothing here can be switched on: a search with no location
        looks across the whole world and pays for every posting it returns.
        None means the caller did not say, which only tests do.

        `titles_error` is the reason the title suggestion failed, if it did.
        """
        while self._form.count():
            item = self._form.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._rows = []
        self._new_labels = []
        self._where = where
        blocked = where is not None and not where.strip()

        # Show titler failure banner if titles failed.
        if titles_error and not rows:
            self._error_banner.setText(
                tr("onboarding.searches_titles_failed"))
            self._error_banner.show()
        else:
            self._error_banner.hide()

        _TYPE_LABELS = {
            "title": tr("searches.match_title"),
            "description": tr("searches.match_description"),
            "both": tr("searches.match_both"),
        }
        for label, _titles, _dk, enabled, *rest in rows:
            search_type = rest[0] if rest else "title"
            box = QCheckBox(label)
            box.setChecked(bool(enabled) and not blocked)
            box.setEnabled(not blocked)
            box.stateChanged.connect(lambda *_: self._refresh())
            row_layout = QHBoxLayout()
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(6)
            row_layout.addWidget(box)
            tag = QLabel(_TYPE_LABELS.get(search_type, search_type))
            tag.setStyleSheet("color:#8896a4;font-size:11px;")
            row_layout.addWidget(tag)
            row_layout.addStretch(1)
            row_widget = QWidget()
            row_widget.setLayout(row_layout)
            self._form.addWidget(row_widget)
            self._rows.append((label, box))
        # Without this the layout shares the scroll area's spare height out
        # between the rows, and five searches spread down the whole window.
        self._form.addStretch(1)
        self._refresh()

    def _type_changed(self) -> None:
        st = self._type_combo.currentData()
        show_dk = st in ("description", "both")
        self._dk_label.setVisible(show_dk)
        self._dk_field.setVisible(show_dk)

    def _add_search(self) -> None:
        """Add a user-typed search to the checkbox list."""
        text = self._add_field.text().strip()
        if not text:
            return
        existing = {label.lower() for label, _box in self._rows}
        if text.lower() in existing:
            self._add_field.clear()
            return
        dk_text = self._dk_field.text().strip()
        dk = [k.strip() for k in dk_text.split(",") if k.strip()] if dk_text else None
        search_type = self._type_combo.currentData() or "title"
        blocked = self._where is not None and not self._where.strip()
        box = QCheckBox(text)
        box.setChecked(not blocked)
        box.setEnabled(not blocked)
        box.stateChanged.connect(lambda *_: self._refresh())
        stretch_idx = self._form.count() - 1
        if stretch_idx < 0:
            stretch_idx = 0
        self._form.insertWidget(stretch_idx, box)
        self._rows.append((text, box))
        self._new_labels.append((text, dk, search_type))
        self._add_field.clear()
        self._dk_field.clear()
        self._type_combo.setCurrentIndex(0)
        self._refresh()

    def new_labels(self) -> list[tuple[str, list[str] | None, str]]:
        """(label, description_keywords, search_type) added by the user."""
        return list(self._new_labels)

    def selections(self) -> list[tuple[str, bool]]:
        return [(label, box.isChecked()) for label, box in self._rows]

    @property
    def any_enabled(self) -> bool:
        return any(on for _label, on in self.selections())

    def _refresh(self) -> None:
        if not self._rows:
            self.note.setText(tr("onboarding.searches_none"))
        elif self._where is not None and not self._where.strip():
            self.note.setText(tr("onboarding.searches_nowhere"))
        elif not self.any_enabled:
            self.note.setText(tr("onboarding.searches_off"))
        elif self._where:
            self.note.setText(tr("onboarding.searches_where", where=self._where))
        else:
            self.note.setText("")
        self.changed.emit()


class TermsPage(QWidget):
    """Step zero: the terms, and a box that has to be ticked.

    NOT SKIPPABLE, and that is the whole point of it. The data licence behind
    Dawnlist's feed requires every subscriber to be bound by written terms, and
    neither store checkout shows Dawnlist's — Apple's shows Apple's own EULA
    and the Microsoft listing is free. A link in Settings makes the terms
    findable; only this makes them agreed.
    """

    changed = Signal()

    def __init__(self, *, again: bool = False, parent=None):
        super().__init__(parent)
        from app.onboarding.terms import TERMS_LAST_UPDATED
        from app.ui.settings import TERMS_URL

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 16)
        layout.setSpacing(12)

        heading = QLabel(tr("onboarding.terms_heading"))
        heading.setObjectName("stepHeading")
        layout.addWidget(heading)

        if again:
            # A different sentence for a different situation: somebody who
            # agreed in the past is not being asked for the first time, and
            # being shown the first-time wording reads as the app forgetting.
            note = QLabel(reflow(tr("onboarding.terms_changed")))
            note.setObjectName("disagreement")
            note.setWordWrap(True)
            layout.addWidget(note)

        body = QLabel(reflow(tr("onboarding.terms_body")))
        body.setObjectName("stepBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        # The date is shown because it is what the user is agreeing to, and
        # what decides whether they are asked again later.
        self.link = QLabel(
            f'<a href="{TERMS_URL}">'
            + tr("onboarding.terms_link", date=TERMS_LAST_UPDATED) + "</a>")
        self.link.setObjectName("termsLink")
        self.link.setOpenExternalLinks(True)
        self.link.setWordWrap(True)
        layout.addWidget(self.link)

        self.agree = QCheckBox(tr("onboarding.terms_agree"))
        self.agree.stateChanged.connect(lambda *_: self.changed.emit())
        layout.addWidget(self.agree)

        layout.addStretch(1)
        self.setStyleSheet(ONBOARDING_STYLESHEET)

    @property
    def agreed(self) -> bool:
        return self.agree.isChecked()


class TermsWindow(QWidget):
    """The same page on its own, for somebody who has already set up.

    The terms can change after setup, and the promise in them is that the user
    is asked again. Sending that person back through the whole wizard to tick
    one box would be absurd, so the step is a widget and this is the other
    place it appears.
    """

    accepted = Signal()

    def __init__(self, *, again: bool = False, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("onboarding.title"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.page = TermsPage(again=again)
        layout.addWidget(self.page, 1)

        row = QHBoxLayout()
        row.setContentsMargins(24, 0, 24, 20)
        self.btn_quit = QPushButton(tr("onboarding.terms_quit"))
        self.btn_quit.setObjectName("secondary")
        self.btn_accept = QPushButton(tr("onboarding.terms_accept"))
        self.btn_accept.setObjectName("primary")
        self.btn_accept.setEnabled(False)
        row.addWidget(self.btn_quit)
        row.addStretch(1)
        row.addWidget(self.btn_accept)
        layout.addLayout(row)

        self.setStyleSheet(ONBOARDING_STYLESHEET)
        self.page.changed.connect(
            lambda: self.btn_accept.setEnabled(self.page.agreed))
        self.btn_accept.clicked.connect(self.accepted)
        # Closing rather than agreeing leaves the terms unaccepted, which is
        # the honest outcome: the application simply asks again next time.
        self.btn_quit.clicked.connect(self.close)


def _show_change_log(versions, *, parent=None) -> None:
    """Pop a dialog listing saved document versions with change summaries.

    `versions` is a list of DocumentVersion objects, newest first. The dialog
    is informational — no editing, no restore.
    """
    from PySide6.QtWidgets import QDialog, QDialogButtonBox

    dlg = QDialog(parent)
    dlg.setWindowTitle(tr("onboarding.history_title"))
    dlg.resize(520, 360)
    lay = QVBoxLayout(dlg)

    if not versions:
        lay.addWidget(QLabel(tr("onboarding.history_empty")))
    else:
        text = QTextBrowser()
        text.setOpenExternalLinks(False)
        lines = []
        for v in versions:
            ts = v.created_at.replace("T", " ").replace("+00:00", " UTC")
            summary = v.change_summary or tr("onboarding.history_initial")
            kind_label = (tr("onboarding.factsheet_label")
                          if v.kind == "factsheet"
                          else tr("onboarding.brief_label"))
            lines.append(f"<b>v{v.version}</b> — {ts}<br>"
                         f"<small>{kind_label}: {summary}</small>")
        text.setHtml("<br><br>".join(lines))
        lay.addWidget(text, 1)

    buttons = QDialogButtonBox(QDialogButtonBox.Close)
    buttons.rejected.connect(dlg.reject)
    lay.addWidget(buttons)
    dlg.exec()


#: The steps, by name. They were bare integers compared in four places
#: (`index < 4`, `index == 3`, `index == 1`), which is fine until a step is
#: inserted — and a step was: nothing in this wizard ever asked the user to
#: subscribe, so a new install finished setup, reached a feed it had not paid
#: for, and was told there was nothing to calibrate against.
#
# The terms come FIRST because they govern everything after them: the CVs are
# read, a key is spent and postings are fetched from a supplier whose licence
# requires the user to be bound before any of it reaches them.
STEP_TERMS = 0
STEP_INGEST = 1
STEP_KEY = 2
STEP_ENTITLEMENT = 3
STEP_PROFILE = 4
STEP_INTERVIEW = 5
STEP_SEARCHES = 6
STEP_CALIBRATION = 7
FIRST_STEP = STEP_TERMS
LAST_STEP = STEP_CALIBRATION

#: What setup opens at where the screen has room for it. Capped against the
#: actual screen by `OnboardingWizard.fit_to_screen`.
PREFERRED_SIZE = (900, 780)

#: How a saved step is written down. BY NAME, never by index: inserting a step
#: at the front — which is exactly what the terms step did — would otherwise
#: reopen every saved setup one step off from where it was left.
STEP_NAMES = {
    STEP_TERMS: "terms",
    STEP_INGEST: "ingest",
    STEP_KEY: "key",
    STEP_ENTITLEMENT: "entitlement",
    STEP_PROFILE: "profile",
    STEP_INTERVIEW: "interview",
    STEP_SEARCHES: "searches",
    STEP_CALIBRATION: "calibration",
}
STEP_INDEX = {name: index for index, name in STEP_NAMES.items()}

#: Long enough that typing does not write a row per keystroke, short enough
#: that a crash costs a sentence rather than a session.
SAVE_DELAY_MS = 800
SAVE_INDICATOR_MS = 3000    # how long the "Saved ✓" stays visible


class OnboardingWizard(QWidget):
    """Ingest, then the gate.

    The wizard exists so the gate is reachable, but it is NOT what enforces the
    gate — `morning_run` does. A gate enforced only by the screen that presents
    it is a gate the scheduled run walks straight past, so this window can be
    closed at any point and the app simply refuses to run until the gate is
    passed properly.
    """

    completed = Signal(object)          # CalibrationResult
    documents_ready = Signal(str, str)  # factsheet, brief
    scope_ready = Signal(object)        # dict of profile scope parts

    def __init__(self, *, extract, sample, drafter=None, titler=None,
                 searches=None, set_search=None, save_search=None,
                 entitlement_panel=None,
                 where=None, accept_terms=None, terms_accepted=False,
                 confirm=None, load_draft=None, save_draft=None,
                 keep_alerts=None, parent=None):
        """`extract(paths) -> (names, warnings)` and `sample() -> [items]` are
        injected, so the wizard neither reads disks nor calls a model itself.

        `searches() -> [(label, titles, enabled)]` and
        `set_search(label, enabled)` are the same idea for the saved searches.
        Both default to None so existing callers and tests keep working; the
        step simply shows nothing to switch on.

        `save_search(label)` persists a new search the user typed during
        onboarding. Called before `set_search` so the search exists in the
        database before it is enabled.
        """
        super().__init__(parent)
        self._extract = extract
        self._sample = sample
        #: `keep_alerts(paths) -> int`: files job-alert emails beside the
        #: database, where calibration reads them. Injected like the rest.
        self._keep_alerts = keep_alerts
        self._searches = searches
        self._set_search = set_search
        self._save_search = save_search
        #: `where() -> str`, the place the seeded searches look ("" if none).
        self._where = where
        #: Called once, when the user leaves the terms step having agreed.
        #: Injected so this widget records nothing itself.
        self._accept_terms = accept_terms
        #: `confirm() -> bool`, asked before anything the user cannot undo.
        #: Injected so a test never waits on a modal nobody is there to close.
        self._confirm = confirm
        #: `save_draft(dict)` and `load_draft() -> dict`. Injected, so the
        #: wizard keeps knowing nothing about where anything is stored.
        self._save_draft = save_draft
        #: True once a save has actually failed. Closing then says so, because
        #: that is the one case where the work really would be lost.
        self._draft_failed = False
        #: Set while restoring and while finishing, so neither writes a draft
        #: back over the one it is reading or the flow it has just completed.
        self._restoring = False
        self._finishing = False
        #: Where to resume once the terms are agreed, for somebody who left
        #: part-way through and came back to revised terms.
        self._resume_step = None
        self._corpus = None
        #: The files that were READ, as opposed to the ones dropped. Next on
        #: the first step asks this: a drop of nothing but scans leaves the
        #: later steps with no text to work on.
        self._names: list[str] = []
        #: Every file the user has added, in the order they added them.
        self._paths: list[Path] = []
        #: Slow work in flight. Both block the step they belong to: leaving
        #: mid-read or mid-fetch lands the answer on a screen nobody is on.
        self._sampling = False
        self._extract_task = None
        self._sample_task = None
        #: The switched-on searches the postings on the gate were fetched for,
        #: and the postings themselves. Going Back and forward again used to
        #: re-fetch — paying a second time for the same rows and discarding
        #: every decision the user had made on them.
        self._sample_key = None
        self._sample_items = None
        #: Where the ⋯ menu was opened from, so Next out of the subscribe panel
        #: returns there rather than jumping forward past unfinished steps.
        self._return_to = None

        self.setWindowTitle(tr("onboarding.title"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.stack = QStackedWidget()
        self.terms = TermsPage()
        self.ingest = IngestPage()
        # The key step sits BETWEEN ingest and calibration, because calibration
        # fetches live postings and assesses them — it is the first thing that
        # actually spends the user's money, so they must have supplied the key
        # before they reach it.
        from app.ui.settings import KeyPanel
        self.keys = KeyPanel()
        # The interview runs AFTER the key, because it is a model call. It runs
        # BEFORE calibration, because calibration corrects verdicts made against
        # the brief this step produces — without it there is nothing to correct.
        # WHERE THE USER ACTUALLY SUBSCRIBES, which until now was nowhere.
        #
        # Both panels existed and both lived in Settings, which onboarding
        # never opens and never mentions. So the answer to "when does a user
        # subscribe?" was: they do not. They finish setting up, the feed
        # refuses because nothing has been bought, and calibration reports
        # that there were not enough live postings — which reads as an empty
        # market rather than an unpaid subscription.
        #
        # It sits directly after the Anthropic key because the two questions
        # are the same question — what this app needs before it can work — and
        # before the interview, which is the first screen that spends money.
        self.entitlement = entitlement_panel or QWidget()
        self.profile = ProfilePage()
        self.interview = InterviewPage(drafter=drafter, titler=titler)
        self.calibration = CalibrationPage()
        self.searches = SearchesPage()
        self.stack.addWidget(self.terms)
        self.stack.addWidget(self.ingest)
        self.stack.addWidget(self.keys)
        self.stack.addWidget(self.entitlement)
        self.stack.addWidget(self.profile)
        self.stack.addWidget(self.interview)
        # BETWEEN the interview and calibration, because the seeds are written
        # from the aim when the interview is left, and calibration needs at
        # least one of them switched on to fetch anything at all.
        self.stack.addWidget(self.searches)
        self.stack.addWidget(self.calibration)
        # THE STACK SCROLLS, THE NAVIGATION DOES NOT. Qt enforces a page's
        # minimum height on the window that holds it, so on a short screen the
        # window grew past the desktop and took Back and Next below the bottom
        # edge with it — leaving a wizard that could not be advanced at all.
        # Inside a scroll area the window may be shorter than its tallest step.
        frame = QScrollArea()
        frame.setWidgetResizable(True)
        frame.setFrameShape(QFrame.NoFrame)
        frame.setWidget(self.stack)
        from app.ui import enable_touch_scroll
        enable_touch_scroll(frame)
        layout.addWidget(frame, 1)

        nav = QHBoxLayout()
        nav.setContentsMargins(16, 0, 16, 16)
        # ON THE SETUP WIZARD TOO, and that is the point of it. Someone who
        # cannot read English cannot find a language setting that only exists
        # after setup, and someone who has just been told there is no feed
        # needs the subscription now, not after finishing a flow they cannot
        # use the result of.
        from app.ui.quickmenu import QuickMenu
        self.menu = QuickMenu()
        nav.addWidget(self.menu)
        self.btn_back = QPushButton(tr("onboarding.back"))
        self.btn_back.setObjectName("secondary")
        self.btn_next = QPushButton(tr("onboarding.next"))
        self.btn_next.setObjectName("primary")
        self.btn_back.setEnabled(False)
        self.btn_next.setEnabled(False)      # nothing ingested yet
        nav.addWidget(self.btn_back)
        nav.addStretch(1)
        # Global save indicator — visible on EVERY step, not just interview.
        # Placed between the navigation buttons so it is impossible to miss
        # and impossible to confuse with any page-specific element.
        self._save_status = QLabel()
        self._save_status.setObjectName("ok")
        self._save_status.setAlignment(Qt.AlignCenter)
        nav.addWidget(self._save_status)
        nav.addStretch(1)
        nav.addWidget(self.btn_next)
        layout.addLayout(nav)

        self.setStyleSheet(ONBOARDING_STYLESHEET)

        self.terms.changed.connect(self._refresh_next)
        self.ingest.files_added.connect(self._on_files)
        self.ingest.files_removed.connect(self._on_files_removed)
        self.keys.key_changed.connect(lambda _present: self._refresh_next())
        self.profile.changed.connect(self._touch)
        self.profile.changed.connect(self._refresh_next)
        self.interview.changed.connect(self._refresh_next)
        # Subscribe from the menu goes to the step that already does it,
        # rather than opening a second copy of the same panel somewhere else.
        self.menu.subscribe_requested.connect(self._detour_to_entitlement)
        self.menu.restore_requested.connect(self._restore)
        # The subscribe panel reports its own outcome; the wizard only needs to
        # stop offering the step once it has succeeded.
        if hasattr(self.entitlement, "entitlement_changed"):
            # Subscribing re-asks the current step whether Next is available —
            # it does NOT enable it. Enabling unconditionally is how a user who
            # opened this panel from the ⋯ menu walked out of it past the CV
            # and key steps they had not done.
            self.entitlement.entitlement_changed.connect(
                lambda _ok: self._refresh_next())
        self.btn_next.clicked.connect(self._next)
        self.btn_back.clicked.connect(self._back)
        self.calibration.finished.connect(self._finish)
        self.calibration.review_searches.connect(
            lambda: self._show_step(STEP_SEARCHES))
        self.calibration.alerts_dropped.connect(self._alerts_dropped)

        # SAVED AS THE USER GOES. Closing the window — or a crash, or a
        # machine going to sleep — used to lose the aim, both corrected
        # documents and every answer, all of which cost a model call to
        # produce. Debounced rather than written per keystroke.
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(SAVE_DELAY_MS)
        self._save_timer.timeout.connect(self._save_now)
        # The indicator timer clears the "Saved ✓" text after a few seconds,
        # so it reads as a confirmation flash rather than a permanent label.
        self._indicator_timer = QTimer(self)
        self._indicator_timer.setSingleShot(True)
        self._indicator_timer.setInterval(SAVE_INDICATOR_MS)
        self._indicator_timer.timeout.connect(self._clear_save_indicator)
        self.interview.aim.textChanged.connect(self._touch)
        self.interview.changed.connect(self._touch)
        self.calibration.changed.connect(self._touch)

        self._show_step(STEP_INGEST if terms_accepted else STEP_TERMS)
        if load_draft is not None:
            self._restore_draft(load_draft() or {})

    def fit_to_screen(self, available=None):
        """Size and centre the window against the screen it is opening on.

        It opened at a fixed 900x780. The Microsoft Store's stated minimum
        screen is 1366x768, whose WORKING area is shorter still once the
        taskbar is taken out — so on the commonest small laptop setup opened
        taller than the desktop, with its foot and both navigation buttons
        below the edge of the screen and no way to reach them.

        90% rather than the whole working area: a window flush against every
        edge has nowhere for its own frame and reads as broken.
        """
        if available is None:
            screen = self.screen() or QGuiApplication.primaryScreen()
            if screen is None:            # no display at all: leave it alone
                return None
            available = screen.availableGeometry()

        width = min(PREFERRED_SIZE[0], int(available.width() * 0.9))
        height = min(PREFERRED_SIZE[1], int(available.height() * 0.9))
        self.resize(width, height)
        self.move(available.x() + (available.width() - width) // 2,
                  available.y() + (available.height() - height) // 2)
        return self.geometry()

    def _on_files(self, paths) -> None:
        """MERGED, not replaced. Dropping a second batch used to discard the
        first, so somebody adding old CVs a folder at a time lost everything
        before — which is precisely what the guidance on this screen asks for.
        """
        known = {_same_file(p) for p in self._paths}
        for path in paths:
            if _same_file(path) not in known:
                known.add(_same_file(path))
                self._paths.append(Path(path))
        self._read_files()

    def _on_files_removed(self, paths) -> None:
        dropped = {_same_file(p) for p in paths}
        self._paths = [p for p in self._paths if _same_file(p) not in dropped]
        self._read_files()

    def _read_files(self) -> None:
        """Read the whole set, off the UI thread.

        OFF THE UI THREAD because this opens and parses every file the user has
        added: a PDF of any size, a .docx unpacked, each one a disk read. It
        ran inline on the drop, so the window stopped answering the OS for the
        length of it — "(Not Responding)", which Store Policy 10.4.2 forbids.

        The whole set is re-read rather than the new files alone, because the
        corpus warnings are about the set: "only one CV version" stops being
        true when a second arrives, and would otherwise stay on screen.

        STAGED TO THE APP CONTAINER FIRST. In a Mac App Store sandbox the
        user-selected-file grant from a drag-and-drop expires after the event
        handler returns. The worker thread that reads the files runs later,
        outside that grant, and gets PermissionError. Copying on the main
        thread while the grant is still active puts the data somewhere the
        worker can always reach. Apple rejection 2026-09-18, build 224.
        """
        self.ingest.set_files(self._paths)
        if not self._paths:
            self._corpus = None
            self._names = []
            self.ingest.show_warnings([])
            self._refresh_next()
            return

        self._cleanup_staging()
        paths = list(self._paths)
        staged, self._staging_dir = _stage_for_reading(paths)
        self.ingest.set_reading(True)
        self._refresh_next()
        extract = self._extract
        self._extract_task = run_in_background(
            lambda: extract(staged),
            on_done=self._files_read,
            on_error=self._files_unreadable)

    def _files_read(self, result) -> None:
        self._cleanup_staging()
        names, warnings = result
        self._corpus = list(self._paths)
        self._names = list(names)
        self.ingest.set_reading(False)
        self.ingest.show_warnings(warnings)
        self._refresh_next()

    def _files_unreadable(self, exc) -> None:
        """A failure in the reader itself, as opposed to a file it could not
        read. Shown rather than swallowed: silence here looks like a drop that
        never registered, and the user simply drops the files again."""
        self._cleanup_staging()
        self._names = []
        self.ingest.set_reading(False)
        self.ingest.show_warnings(
            [tr("onboarding.files_unreadable", reason=str(exc)[:200])])
        self._refresh_next()

    def _cleanup_staging(self) -> None:
        import shutil
        staging = getattr(self, "_staging_dir", None)
        if staging and staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        self._staging_dir = None

    @property
    def _reading(self) -> bool:
        return bool(self.ingest.status.text())

    def _show_step(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self._touch()
        self.btn_back.setEnabled(index > FIRST_STEP and not self._sampling)
        # The gate has its own Finish button, so the wizard's Next is hidden
        # there — two buttons that mean different things is how people click
        # the wrong one.
        self.btn_next.setVisible(index < LAST_STEP)
        self._refresh_next()

    def _refresh_next(self) -> None:
        """Whether Next is available, asked of the step the user is ON.

        ONE PLACE, because the gates used to be set from four — a step change,
        a key change, a file drop, and a subscription — and each wrote the
        button directly. Any of them could therefore enable Next for a step
        whose own condition was unmet, and one did: subscribing from the ⋯ menu
        enabled Next unconditionally, so the user walked out of the panel past
        whichever step they had opened it from.
        """
        self.btn_next.setEnabled(self._can_leave(self.stack.currentIndex()))

    def _can_leave(self, index: int) -> bool:
        if index == STEP_TERMS:
            # The one step in this flow that genuinely cannot be skipped.
            return self.terms.agreed
        if index == STEP_INGEST:
            # Warnings never block: an unreadable file is the user's to fix or
            # ignore, and refusing to continue over one would strand someone
            # whose only copy of an old CV is a scan. Something readable must
            # have arrived, though — the next steps have nothing to work on —
            # and not while the reader is still running, or the step is left
            # with a corpus that is still being built.
            return bool(self._names) and not self._reading
        if index == STEP_KEY:
            # Cannot leave without a key: the next screen spends money on the
            # user's account, and an app with no key is inert.
            from app.core import api_key
            return bool(api_key.get())
        if index == STEP_PROFILE:
            # At least a country code — without it the searches page greys out
            # every checkbox because SearchScope.is_set is False.
            return self.profile.has_location
        if index == STEP_INTERVIEW:
            # BOTH DOCUMENTS, AND NO DRAFT IN FLIGHT. Setup could otherwise be
            # finished with nothing written: calibration then recorded the
            # placeholder "# Fit brief" as the brief every later verdict is
            # scored against, and leaving mid-draft threw the answer away.
            return self.interview.has_content and not self.interview.drafting
        # NEITHER THE SUBSCRIPTION NOR THE SEARCHES BLOCK, for the same reason.
        #
        # Requiring the subscription here would trap someone who wants to look
        # before they pay, and the app is deliberately useful without it — the
        # board, the brief and everything already on the machine stay open; it
        # is the live feed that is bought. Requiring a ticked search would trap
        # someone whose suggestions are all wrong.
        return True

    def _next(self) -> None:
        index = self.stack.currentIndex()
        if self._return_to is not None and index == STEP_ENTITLEMENT:
            # A detour from the ⋯ menu ends where it started, whatever step
            # that was — and the gates on that step still apply.
            self._show_step(self._return_to)
            self._return_to = None
        elif index == STEP_TERMS:
            # Recorded on leaving the step rather than on the tick, so the
            # record follows the deliberate action and not a stray click.
            if self._accept_terms is not None:
                self._accept_terms()
            # Somebody who left part-way through and came back to revised terms
            # carries on where they were, not at the beginning again.
            resume, self._resume_step = self._resume_step, None
            self._show_step(resume if resume is not None else STEP_INGEST)
        elif index == STEP_INGEST:
            self._show_step(STEP_KEY)
        elif index == STEP_KEY:
            self._show_step(STEP_ENTITLEMENT)
        elif index == STEP_ENTITLEMENT:
            self._show_step(STEP_PROFILE)
        elif index == STEP_PROFILE:
            # Save the structured profile into the search scope BEFORE the
            # interview, so the searches page will find a location when it
            # arrives. This is the step whose absence caused the greyed-out
            # checkboxes: without it, the location came from model extraction
            # of free text, which silently returned nothing.
            self._save_profile_scope()
            self._show_step(STEP_INTERVIEW)
            # Hand over the corpus but do NOT draft: the aim box is above the
            # button for a reason, and drafting on arrival would spend the
            # user's money on a brief drafted before they said anything.
            if self._corpus is not None and not self.interview.has_content:
                self.interview.set_corpus(self._corpus)
        elif index == STEP_INTERVIEW:
            factsheet, brief = self.interview.documents()
            # Emitting this is what writes the seed searches, so the next
            # screen has something to show. Order matters here.
            self.documents_ready.emit(factsheet, brief)
            if self._searches is not None:
                self.searches.load(
                    self._searches(),
                    where=self._where() if self._where is not None else None,
                    titles_error=getattr(self.interview, '_titles_error', None))
            self._show_step(STEP_SEARCHES)
        elif index == STEP_SEARCHES:
            # Persist any searches the user added during onboarding BEFORE
            # trying to enable them — a search must exist in the database
            # before set_search can toggle it.
            if self._save_search is not None:
                for label, dk, stype in self.searches.new_labels():
                    try:
                        self._save_search(label, dk, stype)
                    except Exception:  # noqa: BLE001
                        pass  # best-effort; the enable below will fail visibly
            enable_failures: list[str] = []
            if self._set_search is not None:
                for label, enabled in self.searches.selections():
                    try:
                        self._set_search(label, enabled)
                    except ValueError:
                        # Refused because the search has no location. Leaving
                        # it off is the right outcome, and Settings says how
                        # to fix it; stopping setup here would strand the user.
                        if enabled:
                            enable_failures.append(label)
            if enable_failures:
                import logging
                logging.getLogger(__name__).warning(
                    "could not enable searches: %s", enable_failures)
            # Only now is there anything to fetch with.
            self._go_to_calibration()

    def _searches_key(self):
        """What the sample depends on: the searches that are switched ON.

        Nothing else changes which postings come back, so nothing else is
        grounds for spending money on a second fetch.
        """
        return tuple(sorted(label for label, on in self.searches.selections()
                            if on))

    def open_for_calibration(self) -> None:
        """Open on the searches step, one click from calibrating.

        For somebody who finished setup without calibrating and comes back from
        the shortlist to do it. The searches step rather than the gate itself:
        arriving at the gate fetches and assesses postings on the user's key,
        which should follow a deliberate Next, never the opening of a window.
        Their documents are already saved, and `finished` reads them from the
        database rather than from the empty pages of this wizard.
        """
        if self._searches is not None:
            self.searches.load(
                self._searches(),
                where=self._where() if self._where is not None else None,
                titles_error=getattr(self.interview, '_titles_error', None))
        if self.stack.currentIndex() == STEP_TERMS:
            self._resume_step = STEP_SEARCHES
        else:
            self._show_step(STEP_SEARCHES)

    def _go_to_calibration(self) -> None:
        """Back then Next used to re-fetch — buying the same rows twice and
        throwing away every decision the user had made on them."""
        key = self._searches_key()
        held = self._sample_items

        if held is not None and len(held) < MIN_DECIDED:
            # The last fetch produced nothing usable — no feed, or an error —
            # so nothing was bought and there is nothing to lose. Somebody who
            # has just subscribed from the ⋯ menu is exactly who gets here, and
            # this is checked BEFORE the key, or an unchanged search list would
            # hold them on an empty gate for ever.
            self._fetch_sample(key)
            return

        if held is not None and self._sample_key == key:
            # Same searches, postings already paid for: show them as they are.
            self._show_step(STEP_CALIBRATION)
            return

        if self.calibration.has_decisions and not self._ask_before_discarding():
            self._show_step(STEP_CALIBRATION)
            return

        self._fetch_sample(key)

    def _alerts_dropped(self, paths) -> None:
        """Keep the dropped job alerts, then read a fresh sample from them."""
        if self._keep_alerts is None or self._sampling:
            return
        try:
            kept = self._keep_alerts(list(paths))
        except Exception as exc:  # noqa: BLE001 - shown, never swallowed
            self.calibration.load_failed(str(exc))
            return
        if kept:
            self._fetch_sample(self._searches_key())

    def _ask_before_discarding(self) -> bool:
        """Say what a new fetch costs before it is spent, not after."""
        if self._confirm is not None:
            return self._confirm()

        from PySide6.QtWidgets import QMessageBox

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(tr("onboarding.title"))
        box.setText(reflow(tr("onboarding.discard_sample")))
        refetch = box.addButton(tr("onboarding.discard_sample_refetch"),
                                QMessageBox.AcceptRole)
        keep = box.addButton(tr("onboarding.discard_sample_keep"),
                             QMessageBox.RejectRole)
        # The cheap, reversible answer is the default one.
        box.setDefaultButton(keep)
        box.exec()
        return box.clickedButton() is refetch

    def _fetch_sample(self, key=None) -> None:
        """Fetch and assess the calibration postings, off the UI thread.

        This is the slowest thing in setup by a wide margin — a request per
        switched-on search, then an assessment of everything that comes back —
        and it ran on the UI thread, so the last click of setup froze the
        window for the whole of it with no indication anything was happening.
        """
        self._show_step(STEP_CALIBRATION)
        self.calibration.set_loading()
        self._sample_key = key
        self._sample_items = None
        self._sampling = True
        self._refresh_nav()
        sample = self._sample
        self._sample_task = run_in_background(
            sample, on_done=self._sample_ready, on_error=self._sample_failed)

    def _sample_ready(self, items) -> None:
        self._sampling = False
        self._sample_items = items
        self.calibration.load(items)
        self._refresh_nav()

    def _sample_failed(self, exc) -> None:
        self._sampling = False
        # Nothing was bought, so the next attempt is free: an empty holder
        # rather than None, which is what "fetched and got nothing" looks like.
        self._sample_items = []
        self.calibration.load_failed(str(exc)[:200])
        self._refresh_nav()

    def _refresh_nav(self) -> None:
        """Back and Next while something slow is running.

        Back during a fetch would return the user to a screen whose answer is
        still in flight, and the result would then land on top of whatever they
        did next.
        """
        busy = self._sampling
        self.btn_back.setEnabled(
            self.stack.currentIndex() > FIRST_STEP and not busy)
        self._refresh_next()

    def _detour_to_entitlement(self) -> None:
        """Subscribe from the ⋯ menu, and come back to where you were.

        It used to be a plain jump to the subscribe step, and Next from there
        goes on to the interview — so somebody who opened the menu from the CV
        screen or the key screen walked out past both, arriving at the draft
        with no CVs to draft from and no key to draft with. Where they came
        from is remembered instead.
        """
        current = self.stack.currentIndex()
        if current != STEP_ENTITLEMENT:
            self._return_to = current
        self._show_step(STEP_ENTITLEMENT)

    def _restore(self) -> None:
        """Apple requires Restore to be reachable. The panel owns the actual
        StoreKit call; this only makes sure the user can get to it.

        It looked up `restore`, which on the subscribe panel is the Restore
        BUTTON. A QPushButton is not callable, so the menu item only ever
        turned the page, and nothing was restored.
        """
        self._show_step(STEP_ENTITLEMENT)
        restore = getattr(self.entitlement, "restore_purchases", None)
        if callable(restore):
            restore()

    def _back(self) -> None:
        if (self._return_to is not None
                and self.stack.currentIndex() == STEP_ENTITLEMENT):
            # Back out of a detour is the same journey as Next out of it.
            self._show_step(self._return_to)
            self._return_to = None
            return
        self._show_step(max(FIRST_STEP, self.stack.currentIndex() - 1))

    def _save_profile_scope(self) -> None:
        """Emit the structured profile fields as scope parts.

        Connected in `build_onboarding` to `save_scope(conn, …)`, so the DB
        has a location before the searches page tries to describe it. The
        wizard stays database-free: it knows the SHAPE of the data but never
        the storage.
        """
        parts = self.profile.as_scope_parts()
        parts["seniority_index"] = self.profile.seniority.currentIndex()
        self.scope_ready.emit(parts)

    # -- what setup remembers ----------------------------------------------
    def _touch(self) -> None:
        """Something changed; write it shortly."""
        if self._restoring or self._finishing or self._save_draft is None:
            return
        self._save_timer.start()

    def _save_now(self) -> None:
        if self._restoring or self._finishing or self._save_draft is None:
            return
        try:
            self._save_draft(self.draft())
            self._draft_failed = False
            # Flash "Saved ✓" in the navigation bar so it is visible on EVERY
            # step. The interview page also has its own status label for
            # backward compatibility, but the nav-bar indicator is the primary
            # one now — certainty that the app captured the edit, wherever
            # the user happens to be in the flow.
            self._save_status.setText(tr("onboarding.draft_saved"))
            if self.stack.currentIndex() == STEP_INTERVIEW:
                self.interview.status.setText(tr("onboarding.draft_saved"))
            self._indicator_timer.start()
        except Exception:  # noqa: BLE001
            # A scratchpad that cannot be written must not take setup down with
            # it — but it must not pretend either, so closing says so.
            self._draft_failed = True

    def _clear_save_indicator(self) -> None:
        # Only clear if we wrote it — another status may have arrived since.
        saved = tr("onboarding.draft_saved")
        if self._save_status.text() == saved:
            self._save_status.setText("")
        if self.interview.status.text() == saved:
            self.interview.status.setText("")

    def draft(self) -> dict:
        """Everything unfinished, as plain data."""
        data = self.interview.snapshot()
        data["step"] = STEP_NAMES.get(self.stack.currentIndex(), "ingest")
        data["files"] = [str(path) for path in self._paths]
        data["profile"] = self.profile.snapshot()
        if self._sample_items is not None:
            # The items from the SCREEN, which carry the user's verdicts and
            # sentences; `_sample_items` is only what arrived from the feed.
            data["sample"] = [asdict(w.item) for w in self.calibration._widgets]
            data["sample_key"] = list(self._sample_key or ())
        return data

    def _restore_draft(self, draft: dict) -> None:
        """Put back an unfinished setup, without re-buying anything.

        The postings come back from the draft rather than from the feed: they
        were paid for when they were first fetched, and re-fetching on every
        launch would charge for the same rows again and discard the decisions
        already made on them.
        """
        if not draft:
            return
        self._restoring = True
        try:
            self.interview.restore(draft)
            if "profile" in draft:
                self.profile.restore(draft["profile"])
            self._paths = [Path(f) for f in draft.get("files") or []]
            self._restore_sample(draft)
            wanted = STEP_INDEX.get(draft.get("step"))
        finally:
            self._restoring = False

        if self._paths:
            # Re-read rather than trusted: a file may have been moved or
            # deleted since, and the warnings have to be about what is there
            # now. This is the background read, so it costs no responsiveness.
            self._read_files()
        if wanted is None or wanted in (STEP_TERMS, STEP_INGEST):
            return
        if wanted == STEP_CALIBRATION and not self._sample_items:
            # Nothing to show on the gate, and arriving there would fetch. The
            # searches step is one deliberate click away from that.
            wanted = STEP_SEARCHES
        if wanted == STEP_SEARCHES and self._searches is not None:
            self.searches.load(
                self._searches(),
                where=self._where() if self._where is not None else None)
        if self.stack.currentIndex() == STEP_TERMS:
            # The terms are not skipped to resume a flow. They are agreed, and
            # then the flow resumes.
            self._resume_step = wanted
        else:
            self._show_step(wanted)

    def _restore_sample(self, draft: dict) -> None:
        rows = draft.get("sample")
        if not rows:
            return
        try:
            items = [CalibrationItem(**row) for row in rows]
        except TypeError:
            # A draft written by another version. Losing it costs one fetch;
            # refusing to open setup would cost the whole flow.
            return
        self.calibration.load(items)
        self._sample_items = items
        self._sample_key = tuple(draft.get("sample_key") or ())

    def closeEvent(self, event):  # noqa: N802 - Qt naming
        """Write what is unwritten, and warn only about what is really lost.

        Everything typed is already saved by the time this runs, so there is
        nothing to warn about in the ordinary case — a confirmation on every
        close is how people learn to dismiss confirmations. What IS lost is
        work still in flight, and a draft the store refused to keep.
        """
        if not self._finishing:
            self._save_timer.stop()
            self._save_now()
            if self._unsaved() and not self._ask_before_closing():
                event.ignore()
                return
        super().closeEvent(event)

    def _unsaved(self) -> bool:
        """What closing now would actually destroy.

        NOT "is there anything on screen": everything typed has already been
        written by the time this runs, and a confirmation on every close is how
        people learn to dismiss confirmations without reading them.

        Work in flight only counts where there is somewhere to save it. A
        wizard built without a draft store — the render tools, and tests of a
        single step — was never persisting anything, so there is nothing it
        could be asked to keep.
        """
        if self._draft_failed:
            return True
        in_flight = self._sampling or self._reading or self.interview.drafting
        return bool(in_flight and self._save_draft is not None)

    def _ask_before_closing(self) -> bool:
        if self._confirm is not None:
            return self._confirm()

        from PySide6.QtWidgets import QMessageBox

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(tr("onboarding.title"))
        box.setText(reflow(tr("onboarding.close_unsaved")))
        close = box.addButton(tr("onboarding.close_anyway"),
                              QMessageBox.AcceptRole)
        keep = box.addButton(tr("onboarding.close_keep"),
                             QMessageBox.RejectRole)
        box.setDefaultButton(keep)
        box.exec()
        return box.clickedButton() is close

    def _finish(self) -> None:
        # Set before the signal: the host closes this window from inside it,
        # and a close during finishing is not an abandoned setup.
        self._finishing = True
        self._save_timer.stop()
        self.completed.emit(self.calibration.result())
