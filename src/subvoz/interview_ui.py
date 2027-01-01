"""Espacio de trabajo Qt del modo Entrevista (pestañas, tarjetas STAR y matriz de etiquetas)."""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .config import APP
from .i18n import tr
from .interview import (
    InterviewDeck,
    InterviewTab,
    TagMatch,
    all_deck_cards,
    append_card_markdown,
    format_star_card,
    is_sample_deck,
    load_deck,
    sample_deck,
    sanitize_deck,
    save_deck,
)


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


class InterviewWorkspace(QWidget):
    """Panel multi-pestaña de mazos de entrevista, filtro de competencias y archivos JSON/MD."""

    deck_changed = Signal(str)           # "text" | "title" | "structure"
    position_selected = Signal(int, int)
    status_message = Signal(str, int)
    window_title_changed = Signal(str)

    def __init__(self, get_lang: Callable[[], str], editor_font: QFont, parent=None):
        super().__init__(parent)
        self._get_lang = get_lang
        self._editor_font = editor_font
        self.deck_path: Path | None = None
        self.deck: InterviewDeck = load_deck(self._lang())
        self.dirty = False
        self._loading_deck = False
        self._syncing_tab = False
        self._all_deck_cards: list[TagMatch] = []
        self._tag_index: dict[str, list[TagMatch]] = {}
        self._tab_editors: list[QPlainTextEdit] = []

        iv_layout = QVBoxLayout(self)
        iv_layout.setContentsMargins(0, 0, 0, 0)
        iv_layout.setSpacing(4)

        tab_bar_row = QHBoxLayout()
        tab_bar_row.setContentsMargins(6, 4, 6, 0)
        self.btn_add_tab = QPushButton()
        self.btn_add_tab.clicked.connect(lambda: self.add_tab())
        self.btn_rename_tab = QPushButton()
        self.btn_rename_tab.clicked.connect(lambda: self.rename_tab())
        self.btn_delete_tab = QPushButton()
        self.btn_delete_tab.clicked.connect(self.delete_tab)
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
        self.btn_jump_tag_card.clicked.connect(self.jump_selected_tag_card)
        tag_bar_row.addWidget(self.tag_filter_label)
        tag_bar_row.addWidget(self.tag_box)
        tag_bar_row.addWidget(self.tag_cards_box, 1)
        tag_bar_row.addWidget(self.btn_jump_tag_card)
        iv_layout.addLayout(tag_bar_row)

        self.deck_tabs = QTabWidget()
        self.deck_tabs.setMovable(False)
        self.deck_tabs.currentChanged.connect(self._on_tab_selected)
        iv_layout.addWidget(self.deck_tabs, 1)

        self.rebuild_tabs()

    def _lang(self) -> str:
        return self._get_lang()

    def _t(self, key: str, **kw: object) -> str:
        return tr(self._lang(), key, **kw)

    def _make_deck_editor(self, content: str) -> QPlainTextEdit:
        ed = QPlainTextEdit()
        ed.setFont(self._editor_font)
        ed.setPlaceholderText(self._t("interview.editor_placeholder"))
        ed.setPlainText(content)
        ed.textChanged.connect(self._on_deck_text_changed)
        return ed

    def rebuild_tabs(self) -> None:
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
        self.refresh_tag_matrix()

    def sync_deck(self) -> InterviewDeck:
        for tab, ed in zip(self.deck.tabs, self._tab_editors, strict=False):
            tab.content = ed.toPlainText()
        if self.deck.tabs and 0 <= self.deck_tabs.currentIndex() < len(self.deck.tabs):
            self.deck.active_tab = self.deck_tabs.currentIndex()
        return self.deck.clamp(self._lang())

    def _update_tab_buttons(self) -> None:
        self.btn_delete_tab.setEnabled(len(self.deck.tabs) > 1)
        self.btn_rename_tab.setEnabled(bool(self.deck.tabs))
        self.btn_add_star.setEnabled(bool(self.deck.tabs))

    def refresh_tag_matrix(self) -> None:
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
                self.tag_cards_box.addItem(f"{m.tab_title} · {m.card_title}", (m.tab_index, m.card_index))
        finally:
            self.tag_cards_box.blockSignals(False)
        has_cards = bool(matches)
        self.tag_cards_box.setEnabled(has_cards)
        self.btn_jump_tag_card.setEnabled(has_cards)

    def _on_tag_card_activated(self, idx: int) -> None:
        data = self.tag_cards_box.itemData(idx)
        if isinstance(data, tuple) and len(data) == 2:
            self.jump_to_card(int(data[0]), int(data[1]))

    def jump_selected_tag_card(self) -> None:
        data = self.tag_cards_box.currentData()
        if isinstance(data, tuple) and len(data) == 2:
            self.jump_to_card(int(data[0]), int(data[1]))

    def jump_to_card(self, tab_idx: int, card_idx: int) -> None:
        deck = self.sync_deck()
        if not (0 <= tab_idx < len(deck.tabs)):
            return
        cards = deck.cards_for(tab_idx, self._lang())
        if not cards:
            return
        clamped_card = max(0, min(len(cards) - 1, int(card_idx)))
        deck.active_tab = tab_idx
        deck.active_card = clamped_card
        self.dirty = True
        self._syncing_tab = True
        try:
            if 0 <= tab_idx < self.deck_tabs.count():
                self.deck_tabs.setCurrentIndex(tab_idx)
            if 0 <= tab_idx < len(self._tab_editors):
                ed = self._tab_editors[tab_idx]
                block = ed.document().findBlockByNumber(cards[clamped_card].line_index)
                if block.isValid():
                    ed.setTextCursor(QTextCursor(block))
                    ed.centerCursor()
            self.position_selected.emit(tab_idx, clamped_card)
        finally:
            self._syncing_tab = False

    def sync_prompter_position(self, tab_idx: int, card_idx: int) -> None:
        self.deck.active_tab = tab_idx
        self.deck.active_card = card_idx
        self.dirty = True
        if not self._syncing_tab and 0 <= tab_idx < self.deck_tabs.count():
            self._syncing_tab = True
            try:
                self.deck_tabs.setCurrentIndex(tab_idx)
            finally:
                self._syncing_tab = False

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
            dlg = StarCardDialog(self._lang(), self.window())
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
        self.dirty = True
        self.sync_deck()
        self.refresh_tag_matrix()
        self.deck_changed.emit("text")

    def _on_tab_selected(self, idx: int) -> None:
        if self._loading_deck or self._syncing_tab or not (0 <= idx < len(self.deck.tabs)):
            return
        self.deck.active_tab = idx
        self.deck.active_card = 0
        self.deck.clamp(self._lang())
        self.dirty = True
        self._syncing_tab = True
        try:
            self.position_selected.emit(idx, 0)
        finally:
            self._syncing_tab = False

    def add_tab(self, title: str | None = None) -> bool:
        if title is None:
            default = self._t("interview.tab_new_default")
            name, ok = QInputDialog.getText(
                self.window(), self._t("interview.tab_add"), self._t("interview.tab_add_prompt"), text=default
            )
            if not ok:
                return False
            title = name
        clean = title.strip() or self._t("interview.tab_default", n=len(self.deck.tabs) + 1)
        self.sync_deck()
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
        self.dirty = True
        self._update_tab_buttons()
        self.deck_changed.emit("structure")
        return True

    def rename_tab(self, title: str | None = None) -> bool:
        idx = self.deck_tabs.currentIndex()
        if not (0 <= idx < len(self.deck.tabs)):
            return False
        if title is None:
            name, ok = QInputDialog.getText(
                self.window(),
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
        self.dirty = True
        self.refresh_tag_matrix()
        self.deck_changed.emit("title")
        return True

    def delete_tab(self) -> bool:
        idx = self.deck_tabs.currentIndex()
        if len(self.deck.tabs) <= 1 or not (0 <= idx < len(self.deck.tabs)):
            return False
        self.sync_deck()
        self.deck.tabs.pop(idx)
        self.deck.active_tab = max(0, min(len(self.deck.tabs) - 1, idx))
        self.deck.active_card = 0
        self.rebuild_tabs()
        self.dirty = True
        self.deck_changed.emit("structure")
        return True

    def apply_language(self, old_lang: str | None = None) -> None:
        lang = self._lang()
        self.btn_add_tab.setText(self._t("interview.tab_add"))
        self.btn_rename_tab.setText(self._t("interview.tab_rename"))
        self.btn_delete_tab.setText(self._t("interview.tab_delete"))
        self.btn_add_star.setText(self._t("interview.star_add"))
        self.tag_filter_label.setText(self._t("interview.tag_label"))
        self.btn_jump_tag_card.setText(self._t("interview.tag_jump"))
        # Igual que con el guion: cambiar el mazo de ejemplo solo si no fue modificado.
        if old_lang and old_lang != lang and is_sample_deck(self.sync_deck(), old_lang):
            self.deck = sample_deck(lang)
            self.rebuild_tabs()
        else:
            for ed in self._tab_editors:
                ed.setPlaceholderText(self._t("interview.editor_placeholder"))
            self.refresh_tag_matrix()

    def save_internal(self) -> None:
        if self.dirty:
            try:
                save_deck(self.sync_deck())
                self.dirty = False
            except OSError:
                pass

    def open_file(self) -> None:
        parent = self.window()
        fn, _ = QFileDialog.getOpenFileName(
            parent,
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
            self.status_message.emit(msg, 8000)
            QMessageBox.warning(parent, self._t("interview.file_open_title"), msg)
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
                self.status_message.emit(msg, 8000)
                QMessageBox.warning(parent, self._t("interview.file_open_title"), msg)
                return
            self.deck = sanitize_deck(raw, self._lang())
            self.deck_path = path
            self.rebuild_tabs()
            self.dirty = True
            self.window_title_changed.emit(f"{APP} — {path.name}")
        else:
            self.sync_deck()
            title = path.stem or self._t("interview.tab_new_default")
            self.deck.tabs.append(InterviewTab(title=title, content=text))
            self.deck.active_tab = len(self.deck.tabs) - 1
            self.deck.active_card = 0
            self.rebuild_tabs()
            self.dirty = True
        self.deck_changed.emit("structure")

    def save_file(self) -> bool:
        if self.deck_path is None:
            return self.save_as()
        try:
            save_deck(self.sync_deck(), self.deck_path)
        except OSError as e:
            msg = self._t("file.save_error", path=self.deck_path, err=e)
            self.status_message.emit(msg, 8000)
            QMessageBox.warning(self.window(), self._t("interview.file_save_title"), msg)
            return False
        self.status_message.emit(self._t("status.saved", path=self.deck_path), 3000)
        return True

    def save_as(self) -> bool:
        fn, _ = QFileDialog.getSaveFileName(
            self.window(),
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
        self.window_title_changed.emit(f"{APP} — {self.deck_path.name}")
        return True
