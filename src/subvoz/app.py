"""Ventana principal (editor de guion) y punto de entrada."""
from __future__ import annotations

import faulthandler
import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction, QFont, QIcon, QKeySequence, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .audio import AUDIO_OK, VoiceMeter
from .config import (
    APP,
    APP_MODES,
    atomic_write_private,
    load_conf,
    parse_sections,
    reading_minutes,
    save_conf,
    script_file,
)
from .emoji import ensure_emoji_font
from .i18n import tr
from .interview import (
    BeatMatcher,
    InterviewBeat,
    InterviewTab,
    TagMatch,
    all_deck_cards,
    append_card_markdown,
    deck_remote_state,
    format_star_card,
    is_sample_deck,
    load_deck,
    sample_deck,
    sanitize_deck,
    save_deck,
)
from .prompter import Prompter
from .remote import RemoteBridge
from .settings import SettingsDialog
from .speech import WordTracker
from .speech_models import MODELS, resolve_speech_lang


class StarCardDialog(QDialog):
    """Constructor guiado de tarjetas STAR para el modo Entrevista."""

    def __init__(self, lang: str = "es", parent=None):
        super().__init__(parent)
        self._lang = lang
        self.setWindowTitle(tr(lang, "interview.star_dialog_title"))
        self.setMinimumWidth(460)
        f = QFormLayout(self)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText(tr(lang, "interview.star_title_ph"))
        f.addRow(tr(lang, "interview.star_title"), self.title_edit)

        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText(tr(lang, "interview.star_tags_ph"))
        f.addRow(tr(lang, "interview.star_tags"), self.tags_edit)

        self.s_edit = QLineEdit()
        self.s_edit.setPlaceholderText(tr(lang, "interview.star_ph_s"))
        f.addRow(tr(lang, "interview.star_s"), self.s_edit)

        self.t_edit = QLineEdit()
        self.t_edit.setPlaceholderText(tr(lang, "interview.star_ph_t"))
        f.addRow(tr(lang, "interview.star_t"), self.t_edit)

        self.a_edit = QLineEdit()
        self.a_edit.setPlaceholderText(tr(lang, "interview.star_ph_a"))
        f.addRow(tr(lang, "interview.star_a"), self.a_edit)

        self.r_edit = QLineEdit()
        self.r_edit.setPlaceholderText(tr(lang, "interview.star_ph_r"))
        f.addRow(tr(lang, "interview.star_r"), self.r_edit)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText(tr(lang, "btn.ok"))
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(tr(lang, "btn.cancel"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self) -> dict[str, str]:
        return {
            "title": self.title_edit.text(),
            "tags": self.tags_edit.text(),
            "situation": self.s_edit.text(),
            "task": self.t_edit.text(),
            "action": self.a_edit.text(),
            "result": self.r_edit.text(),
        }


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.conf = load_conf()
        self.voice = VoiceMeter()
        self.voice.set_sensitivity(self.conf["sensitivity"])
        self.word_tracker = WordTracker()
        self.prompter: Prompter | None = None
        self.path: Path | None = None
        self.deck_path: Path | None = None
        self.deck = load_deck(self._lang())
        self._deck_dirty = False
        self._loading_deck = False
        self._syncing_tab = False
        self.remote = RemoteBridge()
        self.remote.command.connect(self.on_remote)
        self.remote_url = ""

        self.setWindowTitle(APP)
        self.resize(900, 640)
        self._editor_font = QFont("monospace")
        self._editor_font.setStyleHint(QFont.StyleHint.Monospace)
        self._editor_font.setPointSize(12)

        self.editor = QPlainTextEdit()
        self.editor.setFont(self._editor_font)
        try:
            self.editor.setPlainText(script_file().read_text(encoding="utf-8"))
        except Exception:
            self.editor.setPlainText(self._t("sample"))

        self.interview_panel = QWidget()
        iv_layout = QVBoxLayout(self.interview_panel)
        iv_layout.setContentsMargins(0, 0, 0, 0)
        iv_layout.setSpacing(4)
        tab_bar_row = QHBoxLayout()
        tab_bar_row.setContentsMargins(6, 4, 6, 0)
        self.btn_add_tab = QPushButton()
        self.btn_add_tab.clicked.connect(lambda: self.add_interview_tab())
        self.btn_rename_tab = QPushButton()
        self.btn_rename_tab.clicked.connect(lambda: self.rename_interview_tab())
        self.btn_delete_tab = QPushButton()
        self.btn_delete_tab.clicked.connect(self.delete_interview_tab)
        self.btn_add_star = QPushButton()
        self.btn_add_star.clicked.connect(lambda: self.add_star_card())
        tab_bar_row.addWidget(self.btn_add_tab)
        tab_bar_row.addWidget(self.btn_rename_tab)
        tab_bar_row.addWidget(self.btn_delete_tab)
        tab_bar_row.addWidget(self.btn_add_star)
        tab_bar_row.addStretch(1)
        iv_layout.addLayout(tab_bar_row)

        tag_bar_row = QHBoxLayout()
        tag_bar_row.setContentsMargins(6, 0, 6, 0)
        self.tag_filter_label = QLabel()
        self.tag_box = QComboBox()
        self.tag_box.currentIndexChanged.connect(self._refresh_tag_cards)
        self.tag_cards_box = QComboBox()
        self.tag_cards_box.activated.connect(self._on_tag_card_activated)
        self.btn_jump_tag_card = QPushButton()
        self.btn_jump_tag_card.clicked.connect(self._jump_selected_tag_card)
        tag_bar_row.addWidget(self.tag_filter_label)
        tag_bar_row.addWidget(self.tag_box)
        tag_bar_row.addWidget(self.tag_cards_box, 1)
        tag_bar_row.addWidget(self.btn_jump_tag_card)
        iv_layout.addLayout(tag_bar_row)
        self._all_deck_cards: list[TagMatch] = []
        self._tag_index: dict[str, list[TagMatch]] = {}

        self.deck_tabs = QTabWidget()
        self.deck_tabs.setMovable(False)
        self.deck_tabs.currentChanged.connect(self._on_tab_selected)
        iv_layout.addWidget(self.deck_tabs, 1)
        self._tab_editors: list[QPlainTextEdit] = []
        self._rebuild_deck_tabs()

        self.stack = QStackedWidget()
        self.stack.addWidget(self.editor)
        self.stack.addWidget(self.interview_panel)
        self.setCentralWidget(self.stack)

        self.toolbar = QToolBar(self._t("toolbar.main"))
        self.toolbar.setMovable(False)
        self.addToolBar(self.toolbar)
        self._actions: list[tuple[QAction, str]] = []

        def act(key, slot, shortcut=None):
            a = QAction(self._t(key), self)
            a.triggered.connect(slot)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            self.toolbar.addAction(a)
            self._actions.append((a, key))
            return a

        act("action.start", self.start_prompter, "Ctrl+Return")
        act("action.stop", self.stop_prompter, "Ctrl+.")
        self.toolbar.addSeparator()
        act("action.open", self.open_file, "Ctrl+O")
        act("action.save", self.save_file, "Ctrl+S")
        act("action.save_as", self.save_as)
        self.toolbar.addSeparator()
        act("action.settings", self.open_settings, "Ctrl+,")
        act("action.help", self.show_help, "F1")
        self.toolbar.addSeparator()
        self.mode_box = QComboBox()
        for app_mode in APP_MODES:
            self.mode_box.addItem(self._t(f"mode.{app_mode}"), app_mode)
        self.mode_box.currentIndexChanged.connect(self._on_mode_box_changed)
        self.toolbar.addWidget(self.mode_box)

        self._dirty = False
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.editor.textChanged.connect(self._on_text_changed)

        self.autosave = QTimer(self)
        self.autosave.timeout.connect(self.save_internal)
        self.autosave.start(5000)

        self.state_timer = QTimer(self)
        self.state_timer.timeout.connect(self.push_state)
        self.state_timer.setInterval(500)

        self.apply_language()
        self.apply_app_mode()
        self.apply_remote()

    def _lang(self) -> str:
        return self.conf.get("language", "es")

    def _app_mode(self) -> str:
        return self.conf.get("app_mode", "teleprompter")

    def _t(self, key: str, **kw: object) -> str:
        return tr(self._lang(), key, **kw)

    def _make_deck_editor(self, content: str) -> QPlainTextEdit:
        ed = QPlainTextEdit()
        ed.setFont(self._editor_font)
        ed.setPlaceholderText(self._t("interview.editor_placeholder"))
        ed.setPlainText(content)
        ed.textChanged.connect(self._on_deck_text_changed)
        return ed

    def _rebuild_deck_tabs(self) -> None:
        self._loading_deck = True
        try:
            self.deck_tabs.clear()
            self._tab_editors = []
            self.deck.clamp(self._lang())
            for tab in self.deck.tabs:
                ed = self._make_deck_editor(tab.content)
                self._tab_editors.append(ed)
                self.deck_tabs.addTab(ed, tab.title)
            if self.deck.tabs:
                self.deck_tabs.setCurrentIndex(self.deck.active_tab)
        finally:
            self._loading_deck = False
        self._update_tab_buttons()
        self._refresh_tag_matrix()

    def _sync_deck_from_editors(self):
        for tab, ed in zip(self.deck.tabs, self._tab_editors, strict=False):
            tab.content = ed.toPlainText()
        if self.deck.tabs and 0 <= self.deck_tabs.currentIndex() < len(self.deck.tabs):
            self.deck.active_tab = self.deck_tabs.currentIndex()
        return self.deck.clamp(self._lang())

    def _update_tab_buttons(self) -> None:
        self.btn_delete_tab.setEnabled(len(self.deck.tabs) > 1)
        self.btn_rename_tab.setEnabled(bool(self.deck.tabs))
        self.btn_add_star.setEnabled(bool(self.deck.tabs))

    def _refresh_tag_matrix(self) -> None:
        prev_tag = self.tag_box.currentData() if self.tag_box.count() else ""
        self._all_deck_cards = all_deck_cards(self.deck, self._lang())
        buckets: dict[str, list[TagMatch]] = {}
        for match in self._all_deck_cards:
            for tag in match.tags:
                buckets.setdefault(tag, []).append(match)
        self._tag_index = dict(sorted(buckets.items()))
        self.tag_box.blockSignals(True)
        try:
            self.tag_box.clear()
            if self._tag_index:
                self.tag_box.addItem(self._t("interview.tag_all", n=len(self._tag_index)), "")
                for tag, matches in self._tag_index.items():
                    self.tag_box.addItem(f"{tag} ({len(matches)})", tag)
                idx = self.tag_box.findData(prev_tag)
                self.tag_box.setCurrentIndex(idx if idx >= 0 else 0)
            else:
                self.tag_box.addItem(self._t("interview.tag_none"), "")
        finally:
            self.tag_box.blockSignals(False)
        self._refresh_tag_cards()

    def _refresh_tag_cards(self, *_args) -> None:
        tag = self.tag_box.currentData() or ""
        matches = self._tag_index.get(tag, []) if tag else self._all_deck_cards
        self.tag_cards_box.blockSignals(True)
        try:
            self.tag_cards_box.clear()
            for m in matches:
                label = f"{m.tab_title} · {m.card_title}"
                self.tag_cards_box.addItem(label, (m.tab_index, m.card_index))
        finally:
            self.tag_cards_box.blockSignals(False)
        has_cards = bool(matches)
        self.tag_cards_box.setEnabled(has_cards)
        self.btn_jump_tag_card.setEnabled(has_cards)

    def _on_tag_card_activated(self, idx: int) -> None:
        data = self.tag_cards_box.itemData(idx)
        if isinstance(data, tuple) and len(data) == 2:
            self.jump_to_deck_card(int(data[0]), int(data[1]))

    def _jump_selected_tag_card(self) -> None:
        data = self.tag_cards_box.currentData()
        if isinstance(data, tuple) and len(data) == 2:
            self.jump_to_deck_card(int(data[0]), int(data[1]))

    def jump_to_deck_card(self, tab_idx: int, card_idx: int) -> None:
        deck = self._sync_deck_from_editors()
        if not (0 <= tab_idx < len(deck.tabs)):
            return
        cards = deck.cards_for(tab_idx, self._lang())
        if not cards:
            return
        clamped_card = max(0, min(len(cards) - 1, int(card_idx)))
        deck.active_tab = tab_idx
        deck.active_card = clamped_card
        self._deck_dirty = True
        self._syncing_tab = True
        try:
            if 0 <= tab_idx < self.deck_tabs.count():
                self.deck_tabs.setCurrentIndex(tab_idx)
            if 0 <= tab_idx < len(self._tab_editors):
                ed = self._tab_editors[tab_idx]
                block = ed.document().findBlockByNumber(cards[clamped_card].line_index)
                if block.isValid():
                    cursor = QTextCursor(block)
                    ed.setTextCursor(cursor)
                    ed.centerCursor()
            if self.prompter is not None and self.prompter.interview_mode:
                self.prompter.select_tab_card(tab_idx, clamped_card)
        finally:
            self._syncing_tab = False
        if self.remote.server is not None:
            self.push_state()
        self.update_status()

    def add_star_card(
        self,
        *,
        title: str | None = None,
        tags: str | list[str] | tuple[str, ...] = "",
        situation: str = "",
        task: str = "",
        action: str = "",
        result: str = "",
    ) -> bool:
        idx = self.deck_tabs.currentIndex()
        if not (0 <= idx < len(self._tab_editors)):
            return False
        if title is None:
            dlg = StarCardDialog(self._lang(), self)
            if not dlg.exec():
                return False
            vals = dlg.values()
            title = vals["title"]
            tags = vals["tags"]
            situation = vals["situation"]
            task = vals["task"]
            action = vals["action"]
            result = vals["result"]
        card_md = format_star_card(
            title,
            tags,
            situation=situation,
            task=task,
            action=action,
            result=result,
            lang=self._lang(),
        )
        ed = self._tab_editors[idx]
        ed.setPlainText(append_card_markdown(ed.toPlainText(), card_md))
        ed.moveCursor(QTextCursor.MoveOperation.End)
        return True

    def _on_deck_text_changed(self) -> None:
        if self._loading_deck:
            return
        self._deck_dirty = True
        self._sync_deck_from_editors()
        self._refresh_tag_matrix()
        if self.prompter is not None and self.prompter.interview_mode:
            self.prompter.build_doc()
            self.prompter.wake()
        if self.remote.server is not None:
            self.push_state()
        self.update_status()

    def _on_tab_selected(self, idx: int) -> None:
        if self._loading_deck or self._syncing_tab or not (0 <= idx < len(self.deck.tabs)):
            return
        self.deck.active_tab = idx
        self.deck.active_card = 0
        self.deck.clamp(self._lang())
        self._deck_dirty = True
        if self.prompter is not None and self.prompter.interview_mode:
            self._syncing_tab = True
            try:
                self.prompter.select_tab(idx)
            finally:
                self._syncing_tab = False
        if self.remote.server is not None:
            self.push_state()
        self.update_status()

    def add_interview_tab(self, title: str | None = None) -> bool:
        if title is None:
            default = self._t("interview.tab_new_default")
            name, ok = QInputDialog.getText(
                self, self._t("interview.tab_add"), self._t("interview.tab_add_prompt"), text=default
            )
            if not ok:
                return False
            title = name
        clean = title.strip() or self._t("interview.tab_default", n=len(self.deck.tabs) + 1)
        self._sync_deck_from_editors()
        tab = InterviewTab(title=clean, content="")
        self.deck.tabs.append(tab)
        self.deck.active_tab = len(self.deck.tabs) - 1
        self.deck.active_card = 0
        self._loading_deck = True
        try:
            ed = self._make_deck_editor("")
            self._tab_editors.append(ed)
            self.deck_tabs.addTab(ed, tab.title)
            self.deck_tabs.setCurrentIndex(self.deck.active_tab)
        finally:
            self._loading_deck = False
        self._deck_dirty = True
        self._update_tab_buttons()
        if self.prompter is not None and self.prompter.interview_mode:
            self.prompter.set_deck(self.deck, active_tab=self.deck.active_tab, active_card=0)
        if self.remote.server is not None:
            self.push_state()
        self.update_status()
        return True

    def rename_interview_tab(self, title: str | None = None) -> bool:
        idx = self.deck_tabs.currentIndex()
        if not (0 <= idx < len(self.deck.tabs)):
            return False
        if title is None:
            name, ok = QInputDialog.getText(
                self,
                self._t("interview.tab_rename"),
                self._t("interview.tab_rename_prompt"),
                text=self.deck.tabs[idx].title,
            )
            if not ok:
                return False
            title = name
        clean = title.strip()
        if not clean:
            return False
        self.deck.tabs[idx].title = clean
        self.deck_tabs.setTabText(idx, clean)
        self._deck_dirty = True
        self._refresh_tag_matrix()
        if self.prompter is not None and self.prompter.interview_mode:
            self.prompter.wake()
        if self.remote.server is not None:
            self.push_state()
        self.update_status()
        return True

    def delete_interview_tab(self) -> bool:
        idx = self.deck_tabs.currentIndex()
        if len(self.deck.tabs) <= 1 or not (0 <= idx < len(self.deck.tabs)):
            return False
        self._sync_deck_from_editors()
        self.deck.tabs.pop(idx)
        self.deck.active_tab = max(0, min(len(self.deck.tabs) - 1, idx))
        self.deck.active_card = 0
        self._rebuild_deck_tabs()
        self._deck_dirty = True
        if self.prompter is not None and self.prompter.interview_mode:
            self.prompter.set_deck(self.deck, active_tab=self.deck.active_tab, active_card=0)
        if self.remote.server is not None:
            self.push_state()
        self.update_status()
        return True

    def _on_mode_box_changed(self, _index: int) -> None:
        mode = self.mode_box.currentData()
        if mode in APP_MODES and mode != self._app_mode():
            self.set_app_mode(mode)

    def set_app_mode(self, mode: str) -> None:
        if mode not in APP_MODES:
            return
        changed = self.conf.get("app_mode") != mode
        self.conf["app_mode"] = mode
        self.apply_app_mode()
        if changed and self.prompter is not None:
            self.start_prompter()
        if self.remote.server is not None:
            self.push_state()

    def apply_app_mode(self) -> None:
        mode = self._app_mode()
        self.stack.setCurrentIndex(1 if mode == "interview" else 0)
        self.mode_box.blockSignals(True)
        try:
            self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(mode)))
        finally:
            self.mode_box.blockSignals(False)
        if self._actions:
            start_key = "action.start_interview" if mode == "interview" else "action.start"
            self._actions[0][0].setText(self._t(start_key))
        self.update_status()

    def apply_language(self, old_lang: str | None = None):
        lang = self._lang()
        self.toolbar.setWindowTitle(self._t("toolbar.main"))
        for action, key in self._actions:
            if key == "action.start" and self._app_mode() == "interview":
                action.setText(self._t("action.start_interview"))
            else:
                action.setText(self._t(key))
        self.mode_box.blockSignals(True)
        try:
            for i, app_mode in enumerate(APP_MODES):
                self.mode_box.setItemText(i, self._t(f"mode.{app_mode}"))
        finally:
            self.mode_box.blockSignals(False)
        self.btn_add_tab.setText(self._t("interview.tab_add"))
        self.btn_rename_tab.setText(self._t("interview.tab_rename"))
        self.btn_delete_tab.setText(self._t("interview.tab_delete"))
        self.btn_add_star.setText(self._t("interview.star_add"))
        self.tag_filter_label.setText(self._t("interview.tag_label"))
        self.btn_jump_tag_card.setText(self._t("interview.tag_jump"))
        self.editor.setPlaceholderText(self._t("editor.placeholder"))
        # Si el usuario aún tiene el guion de ejemplo sin editar, cambiarlo al nuevo idioma.
        if old_lang and old_lang != lang and self.editor.toPlainText().strip() == tr(old_lang, "sample").strip():
            self.editor.setPlainText(self._t("sample"))
        # Igual con el mazo de entrevista si no fue modificado.
        if old_lang and old_lang != lang and is_sample_deck(self._sync_deck_from_editors(), old_lang):
            self.deck = sample_deck(lang)
            self._rebuild_deck_tabs()
        else:
            for ed in self._tab_editors:
                ed.setPlaceholderText(self._t("interview.editor_placeholder"))
            self._refresh_tag_matrix()
        self.remote.lang = lang
        self.update_status()

    def _on_text_changed(self):
        self._dirty = True
        self.update_status()

    # ---------- archivos ----------
    def save_internal(self):
        if self._dirty:
            try:
                atomic_write_private(script_file(), self.editor.toPlainText())
                self._dirty = False
            except OSError:
                pass
        if self._deck_dirty:
            try:
                save_deck(self._sync_deck_from_editors())
                self._deck_dirty = False
            except OSError:
                pass

    def open_file(self):
        if self._app_mode() == "interview":
            fn, _ = QFileDialog.getOpenFileName(
                self,
                self._t("interview.file_open_title"),
                str(Path.home()),
                self._t("interview.file_open_filter"),
            )
            if not fn:
                return
            path = Path(fn)
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as e:
                msg = self._t("file.open_error", path=path, err=e)
                self.status.showMessage(msg, 8000)
                QMessageBox.warning(self, self._t("interview.file_open_title"), msg)
                return
            if path.suffix.lower() == ".json":
                try:
                    raw = json.loads(text)
                    if not (
                        isinstance(raw, dict)
                        and isinstance(raw.get("tabs"), list)
                        and any(isinstance(t, dict) for t in raw["tabs"])
                    ):
                        raise ValueError("invalid interview deck JSON")
                except ValueError as e:
                    msg = self._t("file.open_error", path=path, err=e)
                    self.status.showMessage(msg, 8000)
                    QMessageBox.warning(self, self._t("interview.file_open_title"), msg)
                    return
                self.deck = sanitize_deck(raw, self._lang())
                self.deck_path = path
                self._rebuild_deck_tabs()
                self._deck_dirty = True
                self.setWindowTitle(f"{APP} — {path.name}")
            else:
                self._sync_deck_from_editors()
                title = path.stem or self._t("interview.tab_new_default")
                self.deck.tabs.append(InterviewTab(title=title, content=text))
                self.deck.active_tab = len(self.deck.tabs) - 1
                self.deck.active_card = 0
                self._rebuild_deck_tabs()
                self._deck_dirty = True
            if self.prompter is not None and self.prompter.interview_mode:
                self.prompter.set_deck(self.deck, active_tab=self.deck.active_tab, active_card=self.deck.active_card)
            if self.remote.server is not None:
                self.push_state()
            self.update_status()
            return

        fn, _ = QFileDialog.getOpenFileName(self, self._t("file.open_title"), str(Path.home()),
                                            self._t("file.open_filter"))
        if not fn:
            return
        path = Path(fn)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            msg = self._t("file.open_error", path=path, err=e)
            self.status.showMessage(msg, 8000)
            QMessageBox.warning(self, self._t("file.open_title"), msg)
            return
        self.path = path
        self.editor.setPlainText(text)
        self.setWindowTitle(f"{APP} — {self.path.name}")

    def save_file(self) -> bool:
        if self._app_mode() == "interview":
            if self.deck_path is None:
                return self.save_as()
            try:
                save_deck(self._sync_deck_from_editors(), self.deck_path)
            except OSError as e:
                msg = self._t("file.save_error", path=self.deck_path, err=e)
                self.status.showMessage(msg, 8000)
                QMessageBox.warning(self, self._t("interview.file_save_title"), msg)
                return False
            self.status.showMessage(self._t("status.saved", path=self.deck_path), 3000)
            return True

        if self.path is None:
            return self.save_as()
        try:
            self.path.write_text(self.editor.toPlainText(), encoding="utf-8")
        except OSError as e:
            msg = self._t("file.save_error", path=self.path, err=e)
            self.status.showMessage(msg, 8000)
            QMessageBox.warning(self, self._t("file.save_title"), msg)
            return False
        self.status.showMessage(self._t("status.saved", path=self.path), 3000)
        return True

    def save_as(self) -> bool:
        if self._app_mode() == "interview":
            fn, _ = QFileDialog.getSaveFileName(
                self,
                self._t("interview.file_save_title"),
                str(Path.home() / self._t("interview.file_save_default")),
                self._t("interview.file_save_filter"),
            )
            if not fn:
                return False
            old_path = self.deck_path
            self.deck_path = Path(fn)
            if not self.save_file():
                self.deck_path = old_path
                return False
            self.setWindowTitle(f"{APP} — {self.deck_path.name}")
            return True

        fn, _ = QFileDialog.getSaveFileName(self, self._t("file.save_title"),
                                            str(Path.home() / self._t("file.save_default")),
                                            self._t("file.save_filter"))
        if not fn:
            return False
        old_path = self.path
        self.path = Path(fn)
        if not self.save_file():
            self.path = old_path
            return False
        self.setWindowTitle(f"{APP} — {self.path.name}")
        return True

    # ---------- prompter ----------
    def _configure_audio_tracking(
        self,
        script_text: str = "",
        *,
        beats: tuple[InterviewBeat, ...] | None = None,
        prev_device: str | None = None,
    ) -> None:
        interview = beats is not None
        if not self.conf["voice"] or (interview and self.conf["voice_mode"] != "words"):
            self.voice.set_audio_sink(None)
            self.word_tracker.stop()
            self.voice.stop()
            return

        need_mic = self.voice.stream is None or (
            prev_device is not None and prev_device != self.conf["input_device"]
        )
        if need_mic and not self.voice.start(self.conf["input_device"]):
            self.voice.set_audio_sink(None)
            self.word_tracker.stop()
            key = "status.beats_fallback" if interview else "status.no_mic"
            self.status.showMessage(self._t(key, err=self.voice.error), 8000)
            return

        if self.conf["voice_mode"] != "words":
            self.voice.set_audio_sink(None)
            self.word_tracker.stop()
            return

        lang = resolve_speech_lang(self.conf["speech_lang"], self._lang())
        if self.word_tracker.active and self.word_tracker.lang == lang:
            self.voice.set_audio_sink(self.word_tracker.push_audio)
            return

        self.voice.set_audio_sink(None)
        started = (
            self.word_tracker.start("", lang, aligner=BeatMatcher(beats))
            if interview
            else self.word_tracker.start(script_text, lang)
        )
        if started:
            self.voice.set_audio_sink(self.word_tracker.push_audio)
            return

        if interview:
            self.voice.stop()
        code = self.word_tracker.error_code
        if code == "no_engine":
            err = self._t("settings.model_no_engine")
        elif code == "no_model":
            spec = MODELS.get(lang)
            err = self._t("settings.model_missing", name=spec.name if spec else lang)
        else:
            err = self.word_tracker.error or code or "error"
        fallback_key = "status.beats_fallback" if interview else "status.words_fallback"
        self.status.showMessage(self._t(fallback_key, err=err), 8000)

    def start_prompter(self):
        self.stop_prompter()
        self.save_internal()
        if self._app_mode() == "interview":
            deck = self._sync_deck_from_editors()
            cur_card = deck.current_card(self._lang())
            beats = cur_card.beats if cur_card is not None else ()
            self._configure_audio_tracking(beats=beats)
            self.prompter = Prompter(
                self.conf,
                "",
                self.voice,
                tracker=self.word_tracker,
                deck=deck,
                active_tab=deck.active_tab,
                active_card=deck.active_card,
            )
            self.prompter.deck_position_changed.connect(self._on_prompter_deck_position)
            self.prompter.voice_toggled.connect(self._on_prompter_voice_toggled)
            self.prompter.beat_changed.connect(self._on_prompter_beat_changed)
        else:
            self.voice.set_sensitivity(self.conf["sensitivity"])
            script_text = self.editor.toPlainText()
            self._configure_audio_tracking(script_text)
            self.prompter = Prompter(self.conf, script_text, self.voice, tracker=self.word_tracker)
            self.prompter.voice_toggled.connect(self._on_prompter_voice_toggled)
        self.prompter.closed.connect(self.on_prompter_closed)
        self.prompter.show()
        self.prompter.raise_()
        self.prompter.activateWindow()
        self.prompter.setFocus()
        if self.remote.server is not None:
            self.push_state()

    def _on_prompter_deck_position(self, tab_idx: int, card_idx: int) -> None:
        self.deck.active_tab = tab_idx
        self.deck.active_card = card_idx
        self._deck_dirty = True
        if not self._syncing_tab and 0 <= tab_idx < self.deck_tabs.count():
            self._syncing_tab = True
            try:
                self.deck_tabs.setCurrentIndex(tab_idx)
            finally:
                self._syncing_tab = False
        if self.remote.server is not None:
            self.push_state()
        self.update_status()

    def _on_prompter_beat_changed(self) -> None:
        if self.remote.server is not None:
            self.push_state()

    def _on_prompter_voice_toggled(self):
        if self.prompter is None:
            return
        if self.prompter.interview_mode:
            self._configure_audio_tracking(
                beats=self.prompter.current_card_beats(),
                prev_device=self.conf["input_device"],
            )
            if self.word_tracker.active and self.prompter.completed_beat >= 0:
                self.word_tracker.seek(self.prompter.completed_beat)
            if self.remote.server is not None:
                self.push_state()
            return
        self._configure_audio_tracking(
            self.prompter.text,
            prev_device=self.conf["input_device"],
        )

    def stop_prompter(self):
        if self.prompter is not None:
            self.prompter.close()

    def on_prompter_closed(self):
        self.prompter = None
        self.voice.set_audio_sink(None)
        self.word_tracker.stop()
        self.voice.stop()
        save_conf(self.conf)
        if self.remote.server is not None:
            self.push_state()

    # ---------- remoto ----------
    def apply_remote(self):
        if self.conf["remote"]:
            self.remote_url = self.remote.start(
                int(self.conf["remote_port"]), self.conf["remote_token"], lang=self._lang()
            )
            if self.remote.server is not None:
                self.push_state()
                self.state_timer.start(500)
            else:
                self.remote_url = ""
                self.state_timer.stop()
        else:
            self.state_timer.stop()
            self.remote.stop()
            self.remote_url = ""
        self.update_status()

    def on_remote(self, cmd: str, i: int):
        if self.prompter is None:
            if self._app_mode() == "interview":
                open_cmds = (
                    "toggle", "restart", "tab", "card", "card_jump",
                    "hide", "beat_next", "beat_prev", "timer_reset",
                )
                if cmd in open_cmds:
                    self.start_prompter()
                    if self.prompter is not None and cmd not in ("toggle", "restart"):
                        self.prompter.handle_remote(cmd, i)
                    self.push_state()
                return
            if cmd in ("toggle", "restart"):
                self.start_prompter()
                self.push_state()
            return
        self.prompter.handle_remote(cmd, i)
        self.push_state()

    def push_state(self):
        p = self.prompter
        mode = self._app_mode()
        state = {
            "open": p is not None,
            "paused": bool(p.paused) if p else True,
            "speed": int(self.conf["speed"]),
            "sections": [n for n, _ in parse_sections(self.editor.toPlainText(), self._lang())],
            "app_mode": mode,
            "hidden": bool(p.blanked) if p else False,
            "tabs": [],
            "active_tab": 0,
            "cards": [],
            "active_card": 0,
            "tags": [],
            "all_cards": [],
            "active_beat": 0,
            "completed_beat": -1,
            "beat_count": 0,
            "beats": [],
            "voice_beats": False,
            "timer_elapsed": 0,
            "timer_target": int(self.conf.get("interview_target_sec", 120)),
            "timer_zone": "ok",
        }
        if mode == "interview":
            state.update(deck_remote_state(self._sync_deck_from_editors(), self._lang()))
            if p is not None and p.interview_mode:
                elapsed = int(p.answer_elapsed())
                state["active_beat"] = p.active_beat
                state["completed_beat"] = p.completed_beat
                state["beat_count"] = len(p.current_card_beats())
                state["voice_beats"] = p.using_beat_tracking()
                state["timer_elapsed"] = elapsed
                state["timer_zone"] = p.answer_timer_zone(elapsed)
        self.remote.state = state

    # ---------- ajustes / ayuda ----------
    def open_settings(self):
        old_lang = self._lang()
        old_app_mode = self._app_mode()
        d = SettingsDialog(self.conf, self)
        if d.exec():
            old_device = self.conf["input_device"]
            d.apply()
            save_conf(self.conf)
            self.voice.set_sensitivity(self.conf["sensitivity"])
            self.apply_language(old_lang)
            self.apply_app_mode()
            self.apply_remote()
            if self.prompter is not None:
                if old_app_mode != self._app_mode():
                    self.start_prompter()
                elif self.prompter.interview_mode:
                    deck = self._sync_deck_from_editors()
                    self.prompter.set_deck(
                        deck,
                        active_tab=deck.active_tab,
                        active_card=deck.active_card,
                        reset_timer=False,
                    )
                    self.prompter.apply_mode()
                    new_lang = resolve_speech_lang(self.conf["speech_lang"], self._lang())
                    already_tracking_same = (
                        self.conf["voice"]
                        and self.conf["voice_mode"] == "words"
                        and self.word_tracker.active
                        and self.word_tracker.lang == new_lang
                    )
                    self._configure_audio_tracking(
                        beats=self.prompter.current_card_beats(),
                        prev_device=old_device,
                    )
                    if not already_tracking_same and self.word_tracker.active and self.prompter.completed_beat >= 0:
                        self.word_tracker.seek(self.prompter.completed_beat)
                    self.prompter.wake()
                    if self.remote.server is not None:
                        self.push_state()
                else:
                    self.prompter.sections = parse_sections(self.prompter.text, self._lang())
                    self.prompter.build_doc()
                    self.prompter.apply_mode()
                    new_lang = resolve_speech_lang(self.conf["speech_lang"], self._lang())
                    already_tracking_same = (
                        self.conf["voice"]
                        and self.conf["voice_mode"] == "words"
                        and self.word_tracker.active
                        and self.word_tracker.lang == new_lang
                    )
                    self._configure_audio_tracking(self.prompter.text, prev_device=old_device)
                    if not already_tracking_same:
                        self.prompter.sync_to_offset()
                    self.prompter.wake()

    def show_help(self):
        txt = f"{APP} {__version__}\n\n{self._t('help.body')}{self._t('help.interview')}"
        if self.remote_url:
            txt += self._t("help.remote", url=self.remote_url)
        elif self.remote.error:
            txt += self._t("help.remote_error", err=self.remote.error)
        QMessageBox.information(self, self._t("help.title"), txt)

    def update_status(self):
        if self._app_mode() == "interview":
            deck = self._sync_deck_from_editors()
            msg = self._t("interview.status_summary", tabs=len(deck.tabs), cards=deck.total_cards(self._lang()))
        else:
            n = len(parse_sections(self.editor.toPlainText(), self._lang()))
            words = len(self.editor.toPlainText().split())
            mins = reading_minutes(self.editor.toPlainText())
            msg = self._t("status.summary", words=words, mins=mins, n=n)
        if self.remote_url:
            msg += self._t("status.remote", url=self.remote_url)
        elif self.remote.error:
            msg += self._t("status.remote_error", err=self.remote.error)
        if not AUDIO_OK and self._app_mode() != "interview":
            msg += self._t("status.no_audio")
        self.status.showMessage(msg)

    def closeEvent(self, e):
        self.save_internal()
        self.stop_prompter()
        self.state_timer.stop()
        self.remote.stop()
        self.voice.set_audio_sink(None)
        self.word_tracker.shutdown()
        save_conf(self.conf)
        super().closeEvent(e)


def app_icon() -> QIcon:
    bundled = Path(__file__).with_name("subvoz.svg")
    icon = QIcon.fromTheme("subvoz")
    if icon.isNull() and bundled.exists():
        icon = QIcon(str(bundled))
    return icon if not icon.isNull() else QIcon.fromTheme("accessories-text-editor")


def setup_platform() -> None:
    """En Wayland, Qt no puede posicionar ventanas ni mantenerlas encima;
    XWayland (xcb) sí, así que se usa por defecto."""
    if (os.environ.get("WAYLAND_DISPLAY") and "QT_QPA_PLATFORM" not in os.environ
            and os.environ.get("SUBVOZ_WAYLAND") != "1"):
        os.environ["QT_QPA_PLATFORM"] = "xcb"


_crash_log = None


def enable_crash_log() -> None:
    """Si Qt se cae con un error nativo, el escritorio solo dice «se cerró inesperadamente».
    Así al menos queda la traza de Python en ~/.local/state/subvoz/crash.log."""
    global _crash_log
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    try:
        d = Path(base) / "subvoz"
        d.mkdir(parents=True, exist_ok=True)
        _crash_log = open(d / "crash.log", "a", encoding="utf-8")  # queda abierto toda la sesión
        faulthandler.enable(_crash_log)
    except OSError:
        pass


def main():
    if "--version" in sys.argv:
        print(f"subvoz {__version__}")
        return
    if "--help" in sys.argv or "-h" in sys.argv:
        print(tr(load_conf()["language"], "cli.usage"))
        return
    setup_platform()
    enable_crash_log()
    app = QApplication(sys.argv)
    if ensure_emoji_font() == "none":
        print(f"subvoz: {tr(load_conf()['language'], 'emoji.unavailable')}", file=sys.stderr)
    app.setApplicationName(APP)
    app.setDesktopFileName("subvoz")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())
    w = MainWindow()
    w.show()
    if "--start" in sys.argv:
        QTimer.singleShot(300, w.start_prompter)
    sys.exit(app.exec())

